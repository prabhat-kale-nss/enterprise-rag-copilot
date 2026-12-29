"""Versioned prompt registry (R13).

Each version is one YAML file: backend/prompts/<name>/<version>.yaml. Versions are immutable: their
hashes are kept in prompts.lock.json, and an edited file is refused. To change a prompt, create a
new version with scripts/new_prompt_version.py.
"""

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import yaml

PROMPT_DIR = Path(__file__).resolve().parents[1] / "prompts"
LOCK = PROMPT_DIR / "prompts.lock.json"
FIELDS = ("name", "version", "owner", "model", "variables", "expected_output", "guardrails", "test_cases",
          "change_notes", "system", "user")


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_text(encoding="utf-8").replace("\r\n", "\n").encode()).hexdigest()


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


@lru_cache
def load_all() -> list[dict]:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    prompts = []
    for path in sorted(PROMPT_DIR.glob("*/*.yaml")):
        key = f"{path.parent.name}@{path.stem}"
        if lock.get(key) != _digest(path):
            raise RuntimeError(f"Prompt {key} was edited or is not registered. Create a new version instead.")
        prompt = yaml.safe_load(path.read_text(encoding="utf-8"))
        missing = [f for f in FIELDS if f not in prompt]
        if missing:
            raise RuntimeError(f"Prompt {key} is missing: {', '.join(missing)}")
        prompts.append(prompt)
    return prompts


def get(name: str) -> dict:
    """The highest version is the active one."""
    return max((p for p in load_all() if p["name"] == name), key=lambda p: _key(p["version"]))


def active_versions() -> str:
    return "; ".join(f"{n}@{get(n)['version']}" for n in ("classify_question", "confirm_sensitive", "generate_answer"))


def create_version(name: str, changes: dict, change_notes: str) -> str:
    """Copy the active prompt, apply the changes and register the result as the next minor version."""
    current = get(name)
    major, minor, _ = _key(current["version"])
    version = f"{major}.{minor + 1}.0"
    prompt = {**current, **changes, "version": version, "change_notes": change_notes}
    path = PROMPT_DIR / name / f"{version}.yaml"
    path.write_text(yaml.safe_dump(prompt, sort_keys=False, allow_unicode=True, width=110), encoding="utf-8")
    register(path)
    return version


def register(path: Path) -> None:
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    key = f"{path.parent.name}@{path.stem}"
    if key in lock and lock[key] != _digest(path):
        raise RuntimeError(f"{key} is already registered with different content.")
    lock[key] = _digest(path)
    LOCK.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    load_all.cache_clear()