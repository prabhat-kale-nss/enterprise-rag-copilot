"""Shared helpers. Every evaluation part runs the real API in-process with its own private storage."""

import hashlib
import json
import os
import secrets
import shutil
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "reports" / "raw"
DATASETS = ROOT / "data" / "datasets"


def configure(name: str, **overrides) -> None:
    """Must run before backend.app is imported. Uses a fresh folder under runtime/eval, never the demo data."""
    state = ROOT / "runtime" / "eval" / name
    shutil.rmtree(state, ignore_errors=True)
    state.mkdir(parents=True)
    strategy = overrides.get("CHUNK_STRATEGY", "section")
    template = ROOT / "runtime" / "eval" / f"template_{strategy}"
    secret_file = template / "secrets.json"
    ready = secret_file.exists() and json.loads(secret_file.read_text())["key"] == template_key()
    if ready and name != template.name:  # start from the ready-made knowledge base instead of embedding it again
        shutil.copytree(template, state, dirs_exist_ok=True, ignore=shutil.ignore_patterns("logs", "secrets.json"))
        overrides = {**json.loads(secret_file.read_text())["env"], **overrides}
    env = {"STATE_DIR": state, "JWT_SECRET": secrets.token_hex(32), "DEMO_PASSWORD": secrets.token_hex(8),
           "API_KEY_RETAIL": secrets.token_hex(16), "API_KEY_LOGISTICS": secrets.token_hex(16), "QDRANT_URL": "",
           "RATE_LIMIT_PER_MINUTE": 100000, **overrides}
    os.environ.update({k: str(v) for k, v in env.items()})


def template_key() -> str:
    """Changes whenever the documents, users or ingestion code change, so a stale copy is never used."""
    digest = hashlib.sha256()
    files = [*sorted((ROOT / "data").rglob("*")), *(ROOT / "backend" / "app" / f"{m}.py" for m in (
        "config", "db", "ingestion", "vectorstore", "services", "security"))]
    for path in files:
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


@contextmanager
def api():
    from fastapi.testclient import TestClient

    from backend.app.main import app

    with TestClient(app) as client:
        yield client


def user_id(company: str, department: str, role: str) -> str:
    short = "admin" if role == "Department Admin" else role.lower()
    return f"{'ret' if company == 'Northwind Retail' else 'log'}.{department.lower()}.{short}"


def headers(company: str, department: str, role: str) -> dict:
    from backend.app.security import create_token

    return {"Authorization": f"Bearer {create_token(user_id(company, department, role))}"}


def dataset(name: str) -> list[dict]:
    return json.loads((DATASETS / f"{name}.json").read_text(encoding="utf-8"))


def save_raw(name: str, data) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"{name}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def may_see(user: dict, chunk: dict, today: str) -> bool:
    """The access rule written a second time, independently of the application, to check its results."""
    if chunk["company"] != user["company"]:
        return False
    if chunk["effective_from"] > today or (chunk["superseded_on"] and chunk["superseded_on"] <= today):
        return False
    if chunk["access_level"] == "All staff":
        return True
    same = chunk["department"] == user["department"]
    return same and (chunk["access_level"] == "Department" or user["role"] in ("Manager", "Department Admin"))


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")