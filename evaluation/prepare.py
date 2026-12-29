"""Build the ready-made knowledge base that tests and evaluations copy.

python -m evaluation.prepare --strategy section
"""

import argparse
import json
import os

from . import common


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", choices=["section", "fixed"], default="section")
    strategy = ap.parse_args().strategy
    folder = common.ROOT / "runtime" / "eval" / f"template_{strategy}"
    marker = folder / "secrets.json"
    if marker.exists() and json.loads(marker.read_text())["key"] == common.template_key():
        print(f"{strategy}: up to date")
        return 0
    common.configure(folder.name, CHUNK_STRATEGY=strategy, LLM_PROVIDER="extractive")
    from backend.app import db, services

    db.init_db()
    print(f"{strategy}:", services.seed())
    services.store.close()
    names = ("JWT_SECRET", "DEMO_PASSWORD", "API_KEY_RETAIL", "API_KEY_LOGISTICS")
    marker.write_text(json.dumps({"key": common.template_key(), "env": {n: os.environ[n] for n in names}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
