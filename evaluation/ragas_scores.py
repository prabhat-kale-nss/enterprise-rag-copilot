"""Score saved answers with RAGAS, using a local judge model (R12).

python -m evaluation.ragas_scores

Only questions with a reference answer from the documents can be scored (21 of 36). Refusals, missing
answers and the like have no context to score; the status accuracy covers them. Finished scores are kept,
so an interrupted run continues where it stopped.
"""

import argparse
import asyncio
import hashlib
import json
import math
import os
import re
import time

from . import common

STRATEGIES = ("section", "fixed")
METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
JUDGE = os.environ.get("JUDGE_MODEL", "qwen2.5-3b-instruct")
JUDGE_URL = os.environ.get("JUDGE_BASE_URL", "http://127.0.0.1:8091/v1")


async def run(limit: int) -> None:
    import instructor
    from openai import AsyncOpenAI
    from ragas.embeddings.base import BaseRagasEmbedding
    from ragas.llms import llm_factory
    from ragas.metrics.collections import AnswerRelevancy, ContextPrecision, ContextRecall, Faithfulness

    from backend.app.vectorstore import embedder

    class LocalEmbedding(BaseRagasEmbedding):
        def embed_text(self, text, **_):
            return embedder.documents([text])[0]

        async def aembed_text(self, text, **_):
            return self.embed_text(text)

    judge = llm_factory(JUDGE, provider="openai", mode=instructor.Mode.JSON_SCHEMA, temperature=0, max_tokens=1200,
                        client=AsyncOpenAI(base_url=JUDGE_URL, api_key="local", timeout=600))
    # The judge is deterministic (temperature 0), so asking it the same thing three times adds nothing: strictness=1.
    metrics = {"faithfulness": Faithfulness(llm=judge),
               "answer_relevancy": AnswerRelevancy(llm=judge, embeddings=LocalEmbedding(), strictness=1),
               "context_precision": ContextPrecision(llm=judge), "context_recall": ContextRecall(llm=judge)}
    path = common.RAW / "ragas.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    work, meta = [], {"judge_model": JUDGE}
    for strategy in STRATEGIES:
        source = json.loads((common.RAW / f"answers_{strategy}.json").read_text(encoding="utf-8"))
        meta[strategy] = source["meta"]
        for r in [r for r in source["results"] if r["expected_documents"]][: limit or None]:
            # Without a citation there is no answer, only the "no draft" notice for the reviewer.
            answer = re.sub(r"\s*\[\d\]", "", r["answer"]) if "[1]" in (r["answer"] or "") else ""
            work.append((strategy, r, answer))
    scores, started = {}, time.perf_counter()

    async def lane(name: str, items: list) -> None:
        """One lane per metric: its prompts share a long prefix that the model server can then reuse."""
        for strategy, r, answer in items:
            q, ref, ctx = r["question"], r["expected_answer"], r["contexts"]
            key = hashlib.sha256(json.dumps([JUDGE, name, q, ref, ctx, answer]).encode()).hexdigest()
            entry = saved.get("scores", {}).get(key)
            if not entry or entry["value"] is None:
                entry = {"strategy": strategy, "question_id": r["question_id"], "category": r["category"],
                         "metric": name}
                args = {"faithfulness": dict(user_input=q, response=answer, retrieved_contexts=ctx),
                        "answer_relevancy": dict(user_input=q, response=answer)}.get(
                            name, dict(user_input=q, reference=ref, retrieved_contexts=ctx))
                if not answer and name in ("faithfulness", "answer_relevancy"):
                    entry |= {"value": 0.0, "note": "no answer was produced for an answerable question"}
                else:
                    try:
                        value = float((await metrics[name].ascore(**args)).value)
                        entry["value"] = None if math.isnan(value) else round(value, 4)
                    except Exception as exc:  # reported as "not measured", never as a number
                        entry |= {"value": None, "note": f"{type(exc).__name__}: {str(exc)[:200]}"}
            scores[key] = entry
            print(f"{time.perf_counter() - started:5.0f}s {strategy:8}{r['question_id']} {name} {entry['value']} "
                  f"{entry.get('note', '')}", flush=True)
            path.write_text(json.dumps({"meta": meta, "scores": {**saved.get("scores", {}), **scores}}, indent=1),
                            encoding="utf-8")

    half = len(work) // 2  # context precision asks the judge once per chunk, so it gets two lanes
    await asyncio.gather(*(lane(m, work) for m in METRICS if m != "context_precision"),
                         lane("context_precision", work[:half]), lane("context_precision", work[half:]))
    path.write_text(json.dumps({"meta": meta, "scores": scores}, indent=1), encoding="utf-8")
    for strategy in STRATEGIES:
        for m in METRICS:
            values = [e["value"] for e in scores.values() if (e["strategy"], e["metric"]) == (strategy, m)]
            good = [v for v in values if v is not None]
            print(f"{strategy} {m}: {sum(good) / max(len(good), 1):.3f} ({len(good)} of {len(values)} measured)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    asyncio.run(run(ap.parse_args().limit))