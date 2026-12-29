"""Business logic. Route handlers call these functions and nothing else."""

import json
import logging
import math
import re
import time
from datetime import date
from pathlib import Path
from threading import Lock

from . import db, ingestion, llm, prompts, workflow
from .config import now_ist, settings
from .security import MANAGER_ROLES, AppError, Principal, redact
from .vectorstore import embedder, store

log = logging.getLogger("copilot")
_doc_lock = Lock()
REJECTED = "A human reviewer checked this question and did not approve an answer. Please contact the department directly."


def health(check: str) -> tuple[int, str, dict]:
    if check == "liveness":
        return 200, "alive", {}
    checks = {"vector_store": "ok" if _seeded and store.reachable() else "unreachable",
              "model_provider": "ok" if llm.provider().reachable() else "unreachable"}
    ready = all(v == "ok" for v in checks.values())
    return (200 if ready else 503), ("ready" if ready else "not ready"), checks


# --- chat -----------------------------------------------------------------------------------------

def ask(user: Principal, question: str, request_id: str) -> dict:
    started, model = time.perf_counter(), llm.provider().model
    row = {"request_id": request_id, "user_id": user.user_id, "company": user.company, "role": user.role,
           "question": redact(question), "prompt_version": prompts.active_versions(), "model": model,
           "created_at": now_ist().isoformat(timespec="seconds")}
    try:
        s = workflow.run(question, user, request_id)
    except Exception as exc:
        log.exception("chat failed request_id=%s", request_id)
        db.insert("conversations", {**row, "status": "Error", "error": type(exc).__name__,
                                    "latency_ms": int((time.perf_counter() - started) * 1000)})
        if isinstance(exc, llm.LLMError):
            raise AppError(503, "model_unavailable", "The AI model is not available. Please try again shortly.") from exc
        raise
    tokens_in, tokens_out = s.get("tokens_in", 0), s.get("tokens_out", 0)
    cost = tokens_in / 1000 * settings.cost_per_1k_input_usd + tokens_out / 1000 * settings.cost_per_1k_output_usd
    pending = s["status"] == "Pending review"
    trace = {k: s.get(k) for k in ("classification", "sensitive_topic", "chunk_ids", "scores", "drafts", "validation",
                                   "retry_count", "low_confidence", "review_status", "review_reason", "final_answer")}
    trace = {"question": redact(question), "user": user.user_id, **json.loads(redact(json.dumps(trace)))}
    db.insert("conversations", {
        **row, "category": s["classification"], "answer": s["final_answer"], "status": s["status"],
        "citations": [] if pending else s["citations"], "chunk_ids": s["chunk_ids"], "scores": s["scores"],
        "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_usd": round(cost, 7),
        "latency_ms": int((time.perf_counter() - started) * 1000),
        "validation": ("passed" if s["validation"][-1]["passed"] else "failed") if s["validation"] else "not needed",
        "sent_to_review": int(pending), "low_confidence": int(s["low_confidence"]), "state": trace})
    if pending:
        db.insert("reviews", {"review_id": db.new_id("rev"), "request_id": request_id, "company": user.company,
                              "reason": s["review_reason"], "draft_answer": s["draft_answer"],
                              "citations": s["citations"], "created_at": row["created_at"]})
    db.audit(user, "chat.ask", request_id, request_id, reason=s["status"], after={
        "question": question, "chunks": s["chunk_ids"], "answer": s["final_answer"] or s["draft_answer"]})
    log.info("chat request_id=%s user=%s status=%s question=%s", request_id, user.user_id, s["status"], question)
    return _public(db.one("SELECT * FROM conversations WHERE request_id=?", request_id))


def _public(row: dict) -> dict:
    """What the person who asked may see. A pending draft is never included."""
    pending = row["status"] == "Pending review"
    return {"request_id": row["request_id"], "status": row["status"], "question": row["question"],
            "answer": workflow.PENDING if pending else row["answer"],
            "citations": [] if pending else json.loads(row["citations"] or "[]"), "created_at": row["created_at"]}


def get_answer(user: Principal, answer_id: str) -> dict:
    row = db.one("SELECT * FROM conversations WHERE request_id=? AND user_id=? AND status!='Error'",
                 answer_id, user.user_id)
    if not row:
        raise AppError(404, "not_found", "This answer was not found.")
    return _public(row)


def history(user: Principal) -> list[dict]:
    rows = db.query("SELECT c.*, f.rating FROM conversations c LEFT JOIN feedback f ON f.request_id=c.request_id "
                    "AND f.user_id=c.user_id WHERE c.user_id=? AND c.status!='Error' "
                    "ORDER BY c.created_at DESC, c.rowid DESC LIMIT 30", user.user_id)
    return [{**_public(r), "rating": r["rating"]} for r in reversed(rows)]


def give_feedback(user: Principal, answer_id: str, rating: str, comment: str | None, request_id: str) -> str:
    row = db.one("SELECT * FROM conversations WHERE request_id=? AND user_id=? AND status!='Error'",
                 answer_id, user.user_id)
    if not row:
        raise AppError(404, "not_found", "You can only rate your own answers.")
    if row["status"] == "Pending review":
        raise AppError(409, "still_pending", "You can rate this answer after it has been reviewed.")
    feedback_id = db.new_id("fb")
    old = db.one("SELECT rating, comment FROM feedback WHERE request_id=? AND user_id=?", answer_id, user.user_id)
    db.execute("DELETE FROM feedback WHERE request_id=? AND user_id=?", answer_id, user.user_id)
    db.insert("feedback", {"feedback_id": feedback_id, "request_id": answer_id, "user_id": user.user_id,
                           "company": user.company, "rating": rating, "comment": redact(comment) or None,
                           **{k: row[k] for k in ("question", "answer", "chunk_ids", "prompt_version", "model")},
                           "created_at": now_ist().isoformat(timespec="seconds")})
    db.audit(user, "feedback.give", answer_id, request_id, before=old, after={"rating": rating, "comment": comment})
    return feedback_id


# --- reviews --------------------------------------------------------------------------------------

def list_reviews(user: Principal, include_decided: bool) -> list[dict]:
    rows = db.query("SELECT r.*, c.question, c.user_id AS asked_by FROM reviews r JOIN conversations c USING(request_id) "
                    "WHERE r.company=? AND (? OR r.decision IS NULL) ORDER BY r.created_at DESC LIMIT 100",
                    user.company, int(include_decided))
    return [{**r, "answer_request_id": r["request_id"], "citations": json.loads(r["citations"])} for r in rows]


def decide_review(user: Principal, review_id: str, decision: str, final: str | None, reason: str | None,
                  request_id: str) -> tuple[str, str]:
    review = db.one("SELECT r.*, c.user_id AS asked_by FROM reviews r JOIN conversations c USING(request_id) "
                    "WHERE review_id=? AND r.company=?", review_id, user.company)
    if not review:
        raise AppError(404, "not_found", "This review was not found.")
    if review["asked_by"] == user.user_id:
        raise AppError(403, "own_question", "You cannot review your own question.")
    if decision == "edit" and not final:
        raise AppError(422, "final_answer_required", "Write the corrected answer before saving an edit.")
    if decision == "approve" and review["draft_answer"] == workflow.NO_DRAFT:
        raise AppError(422, "no_draft", "There is no draft answer to approve. Edit it or reject it.")
    label = {"approve": "Approved", "edit": "Edited", "reject": "Rejected"}[decision]
    answer = {"approve": review["draft_answer"], "edit": redact(final), "reject": REJECTED}[decision]
    citations = "[]" if decision == "reject" else review["citations"]
    if decision == "edit":  # keep only the citations that the edited text still uses
        kept = [c for c in json.loads(citations) if f"[{c['number']}]" in answer]
        citations = json.dumps(kept, ensure_ascii=False)
    with db.connect() as con:  # one transaction; the WHERE clause stops two reviewers deciding twice
        done = con.execute("UPDATE reviews SET decision=?, final_answer=?, reviewer_id=?, decided_at=? "
                           "WHERE review_id=? AND decision IS NULL",
                           (label, answer, user.user_id, now_ist().isoformat(timespec="seconds"), review_id)).rowcount
        if not done:
            raise AppError(409, "already_decided", "This review has already been decided.")
        con.execute("UPDATE conversations SET status=?, answer=?, citations=?, "
                    "state=json_set(state,'$.review_status',?,'$.final_answer',?) WHERE request_id=?",
                    ("Refused" if decision == "reject" else "Answered", answer, citations, label, answer,
                     review["request_id"]))
    db.audit(user, f"review.{decision}", review_id, request_id, before=review["draft_answer"], after=answer,
             reason=reason)
    return label, answer


# --- documents ------------------------------------------------------------------------------------

def _version_key(version: str) -> list[int]:
    return [int(x) for x in version.split(".")]


def list_documents(user: Principal) -> list[dict]:
    """Applies the same access rule as retrieval. Department Admins also see scheduled versions they manage."""
    today, items = now_ist().date().isoformat(), []
    for d in db.query("SELECT * FROM documents WHERE company=? AND state='active' ORDER BY department, title, version",
                      user.company):
        own = d["department"] == user.department
        in_force = d["effective_from"] <= today and (not d["superseded_on"] or d["superseded_on"] > today)
        manage = own and user.role == "Department Admin"
        visible = d["access_level"] == "All staff" or (own and d["access_level"] == "Department") or (
            own and user.role in MANAGER_ROLES)
        if visible and (in_force or (manage and d["effective_from"] > today)):
            items.append({**d, "can_manage": manage})
    return items


def _save_file(doc_id: str, version: str, filename: str, data: bytes) -> str:
    folder = Path(settings.state_dir) / "uploads"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{doc_id}-v{version}.{filename.rsplit('.', 1)[-1].lower()}"
    path.write_bytes(data)
    return f"uploads/{path.name}"


def _store_version(meta: dict, sections, digest: str, file_path: str, by: str) -> tuple[int, int]:
    chunks, new = ingestion.index_document(meta, sections)
    db.insert("documents", {**meta, "file_path": file_path, "uploaded_by": by, "content_hash": digest,
                            "uploaded_at": now_ist().isoformat(timespec="seconds"), "chunk_count": chunks,
                            "state": "active"})
    return chunks, new


def _result(result: str, d: dict, chunks: int, new: int) -> dict:
    return {"result": result, "doc_id": d["doc_id"], "title": d["title"], "version": d["version"], "chunks": chunks,
            "embeddings_created": new}


def create_document(user: Principal, filename: str, data: bytes, title: str, department: str, access_level: str,
                    effective_from: date | None, request_id: str) -> dict:
    if department != user.department:
        db.security_event(user, "forbidden_action", f"upload to department {department}", request_id)
        raise AppError(403, "forbidden", "You can only add documents to your own department.")
    fmt, sections = ingestion.parse(filename, data)
    digest = ingestion.content_hash(sections)
    with _doc_lock:
        same = db.one("SELECT * FROM documents WHERE company=? AND department=? AND lower(title)=lower(?) "
                      "AND state='active' ORDER BY effective_from DESC", user.company, department, title)
        if same and same["content_hash"] == digest:
            return _result("unchanged", same, same["chunk_count"], 0)
        if same:
            raise AppError(409, "document_exists", f"'{title}' already exists as {same['doc_id']}. Update it instead.")
        prefix = f"{'RET' if user.company == 'Northwind Retail' else 'LOG'}-{department[:3].upper()}-U"
        doc_id = prefix + db.new_id("")[1:7].upper()
        meta = {"doc_id": doc_id, "company": user.company, "department": department, "title": title, "version": "1.0",
                "effective_from": (effective_from or now_ist().date()).isoformat(), "superseded_on": None,
                "access_level": access_level, "format": fmt}
        chunks, new = _store_version(meta, sections, digest, _save_file(doc_id, "1.0", filename, data), user.user_id)
    db.audit(user, "document.create", doc_id, request_id, after={**meta, "chunks": chunks})
    return _result("created", meta, chunks, new)


def _managed_versions(user: Principal, doc_id: str, action: str, request_id: str) -> list[dict]:
    rows = db.query("SELECT * FROM documents WHERE doc_id=? AND company=? AND state='active'", doc_id, user.company)
    if not rows:
        raise AppError(404, "not_found", "This document was not found.")
    if rows[0]["department"] != user.department:
        db.security_event(user, "forbidden_action", f"{action} {doc_id}", request_id)
        raise AppError(403, "forbidden", "You can only manage documents of your own department.")
    return sorted(rows, key=lambda r: _version_key(r["version"]))


def update_document(user: Principal, doc_id: str, filename: str, data: bytes, title: str | None,
                    access_level: str | None, effective_from: date | None, request_id: str) -> dict:
    fmt, sections = ingestion.parse(filename, data)
    digest = ingestion.content_hash(sections)
    with _doc_lock:
        versions = _managed_versions(user, doc_id, "update", request_id)
        latest, today = versions[-1], now_ist().date().isoformat()
        start = (effective_from.isoformat() if effective_from else today)
        meta = {**{k: latest[k] for k in ("doc_id", "company", "department")}, "title": title or latest["title"],
                "version": f"{_version_key(latest['version'])[0] + 1}.0", "effective_from": start,
                "superseded_on": None, "access_level": access_level or latest["access_level"], "format": fmt}
        if latest["content_hash"] == digest and all(meta[k] == latest[k] for k in ("title", "access_level")) and (
                effective_from is None or start == latest["effective_from"]):
            return _result("unchanged", latest, latest["chunk_count"], 0)
        chunks, new = _store_version(meta, sections, digest, _save_file(doc_id, meta["version"], filename, data),
                                     user.user_id)
        for old in versions:
            if start <= today or old["effective_from"] >= start:
                store.delete(doc_id, old["version"])  # replaced now: no stale chunk may remain
                db.execute("UPDATE documents SET state='superseded', superseded_on=? WHERE doc_id=? AND version=?",
                           start, doc_id, old["version"])
            elif not old["superseded_on"] or old["superseded_on"] > start:
                store.set_superseded(doc_id, old["version"], start)  # stays in force until the new one starts
                db.execute("UPDATE documents SET superseded_on=? WHERE doc_id=? AND version=?", start, doc_id,
                           old["version"])
    db.audit(user, "document.update", doc_id, request_id, before={"version": latest["version"]},
             after={**meta, "chunks": chunks})
    return _result("updated", meta, chunks, new)


def delete_document(user: Principal, doc_id: str, request_id: str) -> dict:
    with _doc_lock:
        versions = _managed_versions(user, doc_id, "delete", request_id)
        removed = len(store.doc_chunks(doc_id))
        store.delete(doc_id)
        db.execute("UPDATE documents SET state='deleted' WHERE doc_id=? AND state='active'", doc_id)
    latest = versions[-1]
    db.audit(user, "document.delete", doc_id, request_id, before={"title": latest["title"], "version": latest["version"]})
    return _result("deleted", latest, removed, 0)


# --- audit, monitoring and tracing ----------------------------------------------------------------

def audit_log(user: Principal, limit: int) -> list[dict]:
    return db.query("SELECT * FROM audit_log WHERE company=? ORDER BY timestamp DESC, rowid DESC LIMIT ?",
                    user.company, limit)


def monitoring(user: Principal) -> dict:
    rows = db.query("SELECT * FROM conversations WHERE company=? ORDER BY created_at DESC, rowid DESC", user.company)
    feedback = db.query("SELECT * FROM feedback WHERE company=? ORDER BY created_at DESC", user.company)
    events = db.query("SELECT * FROM security_events WHERE company=? ORDER BY timestamp DESC, rowid DESC", user.company)
    queue = db.one("SELECT COUNT(*) AS n FROM reviews WHERE company=? AND decision IS NULL", user.company)["n"]
    latencies = sorted(r["latency_ms"] for r in rows if r["latency_ms"] is not None)
    answered = [r for r in rows if r["status"] == "Answered"]
    helpful = sum(f["rating"] == "helpful" for f in feedback)
    errors = sum(r["status"] == "Error" for r in rows)
    metrics = {
        "request_volume": len(rows),
        "p95_latency_ms": latencies[math.ceil(0.95 * len(latencies)) - 1] if latencies else None,
        "cost_per_answer_usd": round(sum(r["cost_usd"] or 0 for r in rows) / len(answered), 6) if answered else None,
        "error_rate": round(errors / len(rows), 4) if rows else None,
        "low_confidence_retrievals": sum(r["low_confidence"] or 0 for r in rows),
        "review_queue_size": queue,
        "feedback_ratio": round(helpful / len(feedback), 4) if feedback else None,
        "feedback_helpful": helpful, "feedback_not_helpful": len(feedback) - helpful,
        "blocked_attacks": len(events),
        "status_counts": {s: sum(r["status"] == s for r in rows)
                          for s in ("Answered", "Not in knowledge base", "Pending review", "Refused", "Error")},
    }
    keep = ("request_id", "user_id", "company", "role", "question", "category", "status", "chunk_ids", "scores",
            "prompt_version", "model", "tokens_in", "tokens_out", "latency_ms", "cost_usd", "validation",
            "sent_to_review", "created_at")
    recent = [{**{k: r[k] for k in keep}, "chunk_ids": json.loads(r["chunk_ids"] or "[]"),
               "scores": json.loads(r["scores"] or "[]")} for r in rows[:50]]
    negative = [f for f in feedback if f["rating"] == "not helpful" and f["comment"]][:20]
    return {"company": user.company, "metrics": metrics, "recent_requests": recent, "negative_feedback": negative,
            "security_events": events[:20]}


def trace(user: Principal, answer_id: str) -> dict:
    row = db.one("SELECT * FROM conversations WHERE request_id=? AND company=?", answer_id, user.company)
    if not row:
        raise AppError(404, "not_found", "This request was not found.")
    for key in ("citations", "chunk_ids", "scores", "state"):
        row[key] = json.loads(row[key]) if row[key] else None
    row["review"] = db.one("SELECT review_id, reason, decision, reviewer_id, decided_at FROM reviews WHERE request_id=?",
                           answer_id)
    row["feedback"] = db.query("SELECT rating, comment, created_at FROM feedback WHERE request_id=?", answer_id)
    return row


# --- first start ----------------------------------------------------------------------------------

def seed() -> dict:
    """Load the generated datasets. Unchanged documents are skipped, so running it again embeds nothing."""
    from .security import hash_key, hash_password

    data, before = Path(settings.data_dir), embedder.calls
    datasets = data / "datasets"
    store.ensure_collection()
    if not db.one("SELECT 1 FROM users"):
        if len(settings.jwt_secret) < 32 or not settings.demo_password:
            raise RuntimeError("JWT_SECRET (32+ characters) and DEMO_PASSWORD must be set in .env. Run setup.ps1.")
        password = hash_password(settings.demo_password)
        for u in json.loads((datasets / "users.json").read_text(encoding="utf-8")):
            db.insert("users", {**u, "active": int(u["active"]), "password_hash": password})
        keys = {"Northwind Retail": settings.api_key_retail, "Northwind Logistics": settings.api_key_logistics}
        for c in json.loads((datasets / "api_clients.json").read_text(encoding="utf-8")):
            db.insert("api_clients", {**c, "allowed_endpoints": ",".join(c["allowed_endpoints"]),
                                      "active": int(c["active"] and bool(keys[c["company"]])),
                                      "key_hash": hash_key(keys[c["company"]] or db.new_id("none"))})
    created = skipped = 0
    for d in json.loads((datasets / "documents.json").read_text(encoding="utf-8")):
        # Any existing row (active, replaced or deleted) means this version was already ingested.
        if db.one("SELECT 1 FROM documents WHERE doc_id=? AND version=?", d["doc_id"], d["version"]):
            skipped += 1
            continue
        path = data / d["file_path"]
        _, sections = ingestion.parse(path.name, path.read_bytes())
        meta = {k: d[k] for k in ("doc_id", "company", "department", "title", "version", "effective_from",
                                  "superseded_on", "access_level", "format")}
        _store_version(meta, sections, ingestion.content_hash(sections), d["file_path"], d["uploaded_by"])
        created += 1
    return {"documents_created": created, "documents_skipped": skipped, "embeddings_created": embedder.calls - before}


_seeded = False


def try_seed() -> bool:
    global _seeded
    try:
        log.info("seed %s", seed())
        _seeded = True
    except Exception:
        log.exception("loading the knowledge base failed; the service is not ready")
    return _seeded


def seed_until_ready() -> None:
    while not try_seed():
        time.sleep(5)


def valid_title(title: str) -> bool:
    return bool(re.fullmatch(r"[\w][\w &'(),./-]{2,99}", title))