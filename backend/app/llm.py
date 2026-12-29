"""Configurable LLM provider. The provider is the only place that talks to a model."""

import json
import re

import httpx

from . import prompts
from .config import settings


class LLMError(Exception):
    pass


STOP = set("""a an the of to in on for and or is are was were be been do does did how what which who whom when where why
can could may might must should will would i me my we our us you your it its this that these those with from by at as
if not no any all per there have has had about tell give explain please many much long get gets got need needs""".split())


def words(text: str) -> set[str]:
    """Lower-case content words with a light stem, used for grounding checks."""
    out = set()
    for w in re.findall(r"[a-z]+\d*|\d+(?:[.,]\d+)*", text.lower()):
        if w in STOP:
            continue
        w = w.replace(",", "")
        for suffix in ("ing", "ies", "ed", "es", "s"):
            if w.endswith(suffix) and len(w) - len(suffix) >= 3:
                w = w[: -len(suffix)]
                break
        out.add(w.rstrip("e") or w)
    return out


class OpenAICompatible:
    """Any server with an OpenAI-style /chat/completions endpoint: llama.cpp, Ollama, vLLM or a hosted API."""

    def __init__(self):
        self.model = settings.llm_model
        self._http = httpx.Client(base_url=settings.llm_base_url.rstrip("/") + "/", timeout=settings.llm_timeout_seconds,
                                  headers={"Authorization": f"Bearer {settings.llm_api_key}"})

    def _json(self, system: str, user: str, schema: dict, max_tokens: int, temperature: float) -> tuple[dict, dict]:
        body = {"model": self.model, "temperature": temperature, "max_tokens": max_tokens, "seed": 7,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_schema",
                                    "json_schema": {"name": "result", "strict": True, "schema": schema}}}
        try:
            res = self._http.post("chat/completions", json=body)
            res.raise_for_status()
            data = res.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMError("The model provider is not available.") from exc
        try:
            parsed = json.loads(data["choices"][0]["message"]["content"])
        except (ValueError, KeyError, TypeError):
            parsed = {}  # The validator treats this as a format failure and retries.
        return parsed, data.get("usage") or {}

    def classify(self, question: str) -> tuple[str, dict]:
        p = prompts.get("classify_question")
        labels = ["knowledge_base", "out_of_scope", "sensitive"]
        schema = {"type": "object", "properties": {"category": {"type": "string", "enum": labels}},
                  "required": ["category"], "additionalProperties": False}
        out, usage = self._json(p["system"], p["user"].replace("{question}", question), schema, 20, 0)
        return out.get("category", "knowledge_base"), usage

    def confirm_sensitive(self, question: str) -> tuple[str, dict]:
        p = prompts.get("confirm_sensitive")
        labels = ["disciplinary action", "termination", "pay of a named person", "legal dispute", "whistleblowing",
                  "medical leave", "none"]
        schema = {"type": "object", "properties": {"topic": {"type": "string", "enum": labels}},
                  "required": ["topic"], "additionalProperties": False}
        out, usage = self._json(p["system"], p["user"].replace("{question}", question), schema, 20, 0)
        return out.get("topic", "unclear"), usage

    def generate(self, question: str, chunks: list[dict], feedback: str, attempt: int) -> tuple[dict, dict]:
        p = prompts.get("generate_answer")
        ids = [f"S{i}" for i in range(1, len(chunks) + 1)]
        sources = "\n\n".join(f"[{i}] {c['title']} - {c['section']} (version {c['version']})\n{c['text']}"
                              for i, c in zip(ids, chunks, strict=True))
        user = p["user"].replace("{feedback}", feedback).replace("{sources}", sources).replace("{question}", question)
        schema = {"type": "object", "additionalProperties": False, "required": ["found", "statements"], "properties": {
            "found": {"type": "boolean"},
            "statements": {"type": "array", "maxItems": 4, "items": {
                "type": "object", "additionalProperties": False, "required": ["source", "text"],
                "properties": {"source": {"type": "string", "enum": ids}, "text": {"type": "string"}}}}}}
        return self._json(p["system"], user, schema, 300, 0 if attempt == 0 else 0.4)

    def reachable(self) -> bool:
        try:
            return self._http.get("models", timeout=3).status_code == 200
        except httpx.HTTPError:
            return False


class Extractive:
    """Offline provider for CI. It is NOT a language model: it copies the best-matching sentences."""

    model = "extractive-baseline"

    def classify(self, question: str) -> tuple[str, dict]:
        off_topic = re.search(r"\b(weather|joke|poem|recipe|cricket|football|movie|capital of|president|python code"
                              r"|translate|stock price|song|story)\b", question, re.I)
        return ("out_of_scope" if off_topic else "knowledge_base"), {}

    def generate(self, question: str, chunks: list[dict], feedback: str, attempt: int) -> tuple[dict, dict]:
        target, ranked = words(question), []
        for i, c in enumerate(chunks, start=1):
            context = words(f"{c['title']} {c['section']}")
            for sentence in re.split(r"(?<=[.!?])\s+|\n", c["text"]):
                own = words(sentence)
                hit = len(target & (own | context)) / max(len(target), 1)
                ranked.append((hit + 0.5 * len(target & own) / max(len(target), 1) + c["score"] / 10, hit, i, sentence))
        ranked.sort(key=lambda r: -r[0])
        best = [r for r in ranked[:2] if r[1] >= 0.6]
        return {"found": bool(best), "statements": [{"source": f"S{i}", "text": s} for _, _, i, s in best]}, {}

    def reachable(self) -> bool:
        return True


_provider = None


def provider():
    global _provider
    if _provider is None:
        _provider = {"openai_compatible": OpenAICompatible, "extractive": Extractive}[settings.llm_provider]()
    return _provider