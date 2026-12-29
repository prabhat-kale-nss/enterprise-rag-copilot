"""SQLite storage for application records (vectors live in Qdrant)."""

import json
import sqlite3
import uuid
from contextlib import contextmanager

from .config import now_ist, settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(user_id TEXT PRIMARY KEY, name TEXT, email TEXT, company TEXT,
  department TEXT, role TEXT, active INTEGER, password_hash TEXT);
CREATE TABLE IF NOT EXISTS api_clients(client_id TEXT PRIMARY KEY, company TEXT, name TEXT,
  allowed_endpoints TEXT, active INTEGER, key_hash TEXT);
CREATE TABLE IF NOT EXISTS documents(doc_id TEXT, version TEXT, company TEXT, department TEXT, title TEXT,
  effective_from TEXT, superseded_on TEXT, access_level TEXT, format TEXT, file_path TEXT, uploaded_by TEXT,
  uploaded_at TEXT, content_hash TEXT, chunk_count INTEGER, state TEXT, PRIMARY KEY(doc_id, version));
CREATE TABLE IF NOT EXISTS conversations(request_id TEXT PRIMARY KEY, user_id TEXT, company TEXT, role TEXT,
  question TEXT, category TEXT, answer TEXT, status TEXT, citations TEXT, prompt_version TEXT, model TEXT,
  created_at TEXT, chunk_ids TEXT, scores TEXT, tokens_in INTEGER, tokens_out INTEGER, latency_ms INTEGER,
  cost_usd REAL, validation TEXT, sent_to_review INTEGER, low_confidence INTEGER, error TEXT, state TEXT);
CREATE TABLE IF NOT EXISTS reviews(review_id TEXT PRIMARY KEY, request_id TEXT UNIQUE, company TEXT, reason TEXT,
  draft_answer TEXT, citations TEXT, decision TEXT, final_answer TEXT, reviewer_id TEXT, decided_at TEXT,
  created_at TEXT);
CREATE TABLE IF NOT EXISTS feedback(feedback_id TEXT PRIMARY KEY, request_id TEXT, user_id TEXT, company TEXT,
  rating TEXT, comment TEXT, question TEXT, answer TEXT, chunk_ids TEXT, prompt_version TEXT, model TEXT,
  created_at TEXT, UNIQUE(request_id, user_id));
CREATE TABLE IF NOT EXISTS audit_log(event_id TEXT PRIMARY KEY, user_id TEXT, role TEXT, company TEXT,
  action TEXT, target TEXT, before TEXT, after TEXT, reason TEXT, request_id TEXT, timestamp TEXT);
CREATE TABLE IF NOT EXISTS security_events(event_id TEXT PRIMARY KEY, company TEXT, user_id TEXT, kind TEXT,
  detail TEXT, request_id TEXT, timestamp TEXT);
"""


@contextmanager
def connect():
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(settings.db_path, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def init_db() -> None:
    with connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)


def query(sql: str, *args) -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute(sql, args).fetchall()]


def one(sql: str, *args) -> dict | None:
    rows = query(sql, *args)
    return rows[0] if rows else None


def execute(sql: str, *args) -> int:
    with connect() as con:
        return con.execute(sql, args).rowcount


def insert(table: str, row: dict) -> None:
    """Insert a dict. Table and column names always come from code, never from users."""
    cols = ",".join(row)
    marks = ",".join("?" * len(row))
    values = [json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v for v in row.values()]
    with connect() as con:
        con.execute(f"INSERT INTO {table}({cols}) VALUES({marks})", values)


def new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def audit(principal, action, target, request_id, before=None, after=None, reason=None) -> None:
    from .security import redact

    def clean(value):
        if value is None:
            return None
        return redact(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False))

    insert("audit_log", {
        "event_id": new_id("evt"), "user_id": principal.user_id, "role": principal.role,
        "company": principal.company, "action": action, "target": target, "before": clean(before),
        "after": clean(after), "reason": clean(reason), "request_id": request_id,
        "timestamp": now_ist().isoformat(timespec="seconds"),
    })


def security_event(principal, kind, detail, request_id) -> None:
    from .security import redact

    insert("security_events", {
        "event_id": new_id("sec"), "company": principal.company, "user_id": principal.user_id, "kind": kind,
        "detail": redact(detail)[:300], "request_id": request_id,
        "timestamp": now_ist().isoformat(timespec="seconds"),
    })