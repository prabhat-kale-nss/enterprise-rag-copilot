"""Embeddings and permission-aware vector search (R3).

The access rule is built from the authenticated principal and passed to Qdrant as part of the
search query, so a chunk the user may not see is never returned to the application.
"""

import uuid
from datetime import datetime, time
from pathlib import Path
from threading import RLock

from qdrant_client import QdrantClient
from qdrant_client import models as qm

from .config import IST, now_ist, settings
from .security import MANAGER_ROLES, Principal

FAR_FUTURE = 4102444800  # 2100-01-01: used in the filter when superseded_on is empty
_lock = RLock()


class Embedder:
    """Local ONNX embedding model. `calls` counts embedded texts so tests can prove nothing was re-embedded."""

    def __init__(self):
        self._model = None
        self.calls = 0

    def _load(self):
        if self._model is None:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(settings.embedding_model, cache_dir=settings.embedding_cache)
        return self._model

    def documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        with _lock:
            self.calls += len(texts)
            return [v.tolist() for v in self._load().embed(texts, batch_size=32)]

    def query(self, text: str) -> list[float]:
        with _lock:
            return next(iter(self._load().query_embed(text))).tolist()


embedder = Embedder()


def to_ts(day: str | None) -> int:
    if not day:
        return FAR_FUTURE
    return int(datetime.combine(datetime.fromisoformat(day).date(), time.min, IST).timestamp())


def _eq(key: str, value) -> qm.FieldCondition:
    return qm.FieldCondition(key=key, match=qm.MatchValue(value=value))


def access_filter(principal: Principal, at: datetime | None = None) -> qm.Filter:
    """Section 5.2 access rule: company AND in effect on the date AND access level."""
    now = int((at or now_ist()).timestamp())
    levels: list = [_eq("access_level", "All staff")]
    if principal.department:
        levels.append(qm.Filter(must=[_eq("access_level", "Department"), _eq("department", principal.department)]))
        if principal.role in MANAGER_ROLES:
            levels.append(qm.Filter(must=[_eq("access_level", "Managers only"),
                                          _eq("department", principal.department)]))
    return qm.Filter(must=[
        _eq("company", principal.company),
        qm.FieldCondition(key="effective_from_ts", range=qm.Range(lte=now)),
        qm.FieldCondition(key="superseded_on_ts", range=qm.Range(gt=now)),
        qm.Filter(should=levels),
    ])


class VectorStore:
    def __init__(self):
        self._client = None

    @property
    def client(self) -> QdrantClient:
        with _lock:
            if self._client is None:
                if settings.qdrant_url:
                    self._client = QdrantClient(url=settings.qdrant_url, timeout=5, check_compatibility=False)
                else:
                    path = Path(settings.state_dir) / "qdrant"
                    path.mkdir(parents=True, exist_ok=True)
                    self._client = QdrantClient(path=str(path), force_disable_check_same_thread=True)
            return self._client

    def close(self) -> None:
        with _lock:
            if self._client is not None:
                self._client.close()
                self._client = None

    def ensure_collection(self) -> None:
        with _lock:
            if self.client.collection_exists(settings.collection):
                return
            self.client.create_collection(settings.collection,
                                          vectors_config=qm.VectorParams(size=384, distance=qm.Distance.COSINE))
            if settings.qdrant_url:
                for field in ("company", "department", "access_level", "doc_id", "version"):
                    self.client.create_payload_index(settings.collection, field, qm.PayloadSchemaType.KEYWORD)
                for field in ("effective_from_ts", "superseded_on_ts"):
                    self.client.create_payload_index(settings.collection, field, qm.PayloadSchemaType.INTEGER)

    def reachable(self) -> bool:
        try:
            with _lock:
                return self.client.collection_exists(settings.collection)
        except Exception:
            return False

    @staticmethod
    def _doc_filter(doc_id: str, version: str | None = None) -> qm.Filter:
        must = [_eq("doc_id", doc_id)]
        if version:
            must.append(_eq("version", version))
        return qm.Filter(must=must)

    def doc_chunks(self, doc_id: str, with_vectors: bool = False) -> list:
        with _lock:
            points, _ = self.client.scroll(settings.collection, scroll_filter=self._doc_filter(doc_id),
                                           limit=2000, with_vectors=with_vectors)
        return points

    def upsert(self, chunks: list[dict], vectors: list[list[float]]) -> None:
        points = [qm.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, c["chunk_id"])), vector=v, payload=c)
                  for c, v in zip(chunks, vectors, strict=True)]
        if points:
            with _lock:
                self.client.upsert(settings.collection, points, wait=True)

    def delete(self, doc_id: str, version: str | None = None) -> None:
        with _lock:
            self.client.delete(settings.collection, qm.FilterSelector(filter=self._doc_filter(doc_id, version)),
                               wait=True)

    def set_superseded(self, doc_id: str, version: str, day: str) -> None:
        with _lock:
            self.client.set_payload(settings.collection, {"superseded_on": day, "superseded_on_ts": to_ts(day)},
                                    points=self._doc_filter(doc_id, version), wait=True)

    def search(self, principal: Principal, question: str, top_k: int | None = None,
               at: datetime | None = None) -> list[dict]:
        vector = embedder.query(question)
        with _lock:
            hits = self.client.query_points(settings.collection, query=vector, limit=top_k or settings.top_k,
                                            query_filter=access_filter(principal, at), with_payload=True).points
        return [{**h.payload, "score": round(float(h.score), 4)} for h in hits]


store = VectorStore()