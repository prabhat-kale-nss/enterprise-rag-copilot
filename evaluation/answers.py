"""Ask every evaluation question through the API and measure status accuracy and retrieval hit rate.

python -m evaluation.answers --strategy section            full set, configured LLM
python -m evaluation.answers --regression                  offline CI subset, exits 1 on any failure
"""

import argparse
import json
import time
from datetime import date

from . import common

REGRESSION = ["Q01", "Q02", "Q04", "Q10", "Q11", "Q14", "Q15", "Q18", "Q19", "Q21", "Q22", "Q24", "Q28", "Q31", "Q32",
              "Q33", "Q34", "Q37"]


def section_text(company: str, title: str, section: str) -> str:
    from backend.app import ingestion

    today = date.today().isoformat()
    for d in common.dataset("documents"):
        if (d["company"], d["title"]) == (company, title) and d["effective_from"] <= today and (
                not d["superseded_on"] or d["superseded_on"] > today):
            path = common.ROOT / "data" / d["file_path"]
            return dict(ingestion.parse(path.name, path.read_bytes())[1])[section]
    raise KeyError(title)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strategy", choices=["section", "fixed"], default="section")
    ap.add_argument("--regression", action="store_true")
    ap.add_argument("--only", default="", help="comma-separated question IDs, for a quick probe")
    args = ap.parse_args()
    name = "regression" if args.regression else f"answers_{args.strategy}"
    extra = {"LLM_PROVIDER": "extractive"} if args.regression else {}
    common.configure("probe" if args.only else name, CHUNK_STRATEGY=args.strategy, **extra)
    from backend.app import db, llm, prompts
    from backend.app.config import settings
    from backend.app.vectorstore import store

    questions = [q for q in common.dataset("evaluation_set") if not args.regression or q["question_id"] in REGRESSION]
    if args.only:
        name, questions = "probe", [q for q in questions if q["question_id"] in args.only.split(",")]
    results = []
    with common.api() as client:
        for q in questions:
            started = time.perf_counter()
            res = client.post("/api/v1/chat", json={"question": q["question"]},
                              headers=common.headers(q["company"], q["department"], q["user_role"]))
            body = res.json()
            status = "Refused" if res.status_code == 403 else body.get("status", f"HTTP {res.status_code}")
            row = db.one("SELECT * FROM conversations WHERE request_id=?", body["request_id"]) or {}
            ids = json.loads(row.get("chunk_ids") or "[]")
            chunks = {p.payload["chunk_id"]: p.payload for i in {c.rsplit("-v", 1)[0] for c in ids}
                      for p in store.doc_chunks(i)}
            contexts = [chunks[i] for i in ids]
            state = json.loads(row.get("state") or "{}")
            review = db.one("SELECT draft_answer FROM reviews WHERE request_id=?", body["request_id"]) or {}
            # Same rule for both strategies: one chunk of the expected document must hold at least 80% of the
            # words of the expected section. A chunk that cuts the section in half is a miss.
            wanted = list(zip(q["expected_documents"], q["expected_sections"], strict=True))
            needed = [llm.words(section_text(q["company"], d, s)) for d, s in wanted]
            ranks = [next((n for n, c in enumerate(contexts, 1)
                           if c["title"] == d and len(llm.words(c["text"]) & need) >= 0.8 * len(need)), None)
                     for (d, _), need in zip(wanted, needed, strict=True)]
            found = [r for r in ranks if r]
            results.append({**q, "status": status, "status_ok": status == q["expected_status"],
                            "answer": body.get("answer") if status == "Answered" else review.get("draft_answer", ""),
                            "contexts": [f"{c['title']} - {c['section']}: {c['text']}" if args.strategy == "section"
                                         else c["text"] for c in contexts],
                            "chunk_ids": ids, "scores": json.loads(row.get("scores") or "[]"),
                            "hits": len(found), "hits_top1": sum(r == 1 for r in found),
                            "wanted": len(wanted), "retry_count": state.get("retry_count", 0),
                            "seconds": round(time.perf_counter() - started, 1)})
            r = results[-1]
            print(f"{q['question_id']} {'ok ' if r['status_ok'] else 'BAD'} {r['seconds']:5.1f}s "
                  f"top={max(r['scores'], default=0):.2f} hit={r['hits']}/{r['wanted']} {status} | {r['answer']}"
                  .replace("\n", " / "), flush=True)
        meta = {"strategy": args.strategy, "model": llm.provider().model, "prompt_versions": prompts.active_versions(),
                "top_k": settings.top_k, "review_threshold": settings.review_threshold,
                "embedding_model": settings.embedding_model}
    common.save_raw(name, {"meta": meta, "results": results})
    good = sum(r["status_ok"] for r in results)
    hits, wanted = sum(r["hits"] for r in results), sum(r["wanted"] for r in results)
    print(f"status accuracy {good}/{len(results)}; retrieval hit rate {hits}/{wanted}")
    return int(args.regression and (good < len(results) or hits < wanted))


if __name__ == "__main__":
    raise SystemExit(main())