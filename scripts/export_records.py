"""Save the datasets that the application generates itself (Section 5.3): chunks, conversations, reviews,
feedback and audit log.

Stop the application first, then run: python -m scripts.export_records
"""

import csv
import json

from backend.app import db, security
from backend.app.config import ROOT, settings
from backend.app.vectorstore import store

OUT = ROOT / "reports" / "app_datasets"
TABLES = ("conversations", "reviews", "feedback", "audit_log")


def save(name: str, rows: list[dict]) -> None:
    if not rows:
        raise SystemExit(f"{name} is empty. Use the application first.")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    with (OUT / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"{name}: {len(rows)}")


if __name__ == "__main__":
    for table in TABLES:
        records = db.query(f"SELECT * FROM {table} ORDER BY rowid")
        # Labels such as "generate_answer@1.1.0" look like email addresses, so that column is not checked.
        checked = [{k: v for k, v in r.items() if k != "prompt_version"} for r in records]
        if security.contains_pii(json.dumps(checked, ensure_ascii=False)):
            raise SystemExit(f"{table} contains unmasked personal data. Nothing was exported.")
        save(table, records)
    points = store.client.scroll(settings.collection, limit=10000)[0]
    save("chunks", sorted((p.payload for p in points), key=lambda c: c["chunk_id"]))
    store.close()
