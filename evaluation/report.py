"""Build docs/src/EVALUATION_REPORT.md from the raw measurements. No number is typed by hand.

python -m evaluation.report
"""

import json

from .common import RAW, ROOT, dataset

METRICS = ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
NAMES = {"section": "After (section chunks with title)", "fixed": "Before (fixed 60-word chunks)"}


def load(name):
    return json.loads((RAW / f"{name}.json").read_text(encoding="utf-8"))


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
                     + ["| " + " | ".join(str(c).replace("|", "/").replace("\n", " ") for c in r) + " |" for r in rows])


def mean(values):
    good = [v for v in values if v is not None]
    return f"{sum(good) / len(good):.3f}" if good else "not measured"


def main() -> int:
    answers = {s: load(f"answers_{s}") for s in ("fixed", "section")}
    ragas, security, classifier = load("ragas"), load("security"), load("classifier")
    scores = {(e["strategy"], e["question_id"], e["metric"]): e["value"] for e in ragas["scores"].values()}
    meta, final = answers["section"]["meta"], answers["section"]["results"]
    prompts = {(p["name"], p["version"]): p for p in dataset("prompt_registry")}

    def stat(strategy, key):
        rows = answers[strategy]["results"]
        return sum(r[key] for r in rows), sum(r["wanted"] for r in rows)

    def ragas_values(strategy, metric, category=None):
        return [v for (s, q, m), v in scores.items() if (s, m) == (strategy, metric)
                and (category is None or next(r for r in final if r["question_id"] == q)["category"] == category)]

    comparison = []
    for s in ("fixed", "section"):
        rows = answers[s]["results"]
        comparison.append([NAMES[s], *(mean(ragas_values(s, m)) for m in METRICS),
                           "{} of {}".format(*stat(s, "hits_top1")), "{} of {}".format(*stat(s, "hits")),
                           f"{sum(r['status_ok'] for r in rows)} of {len(rows)}"])
    changed = [[r["question_id"], r["category"], m.replace("_", " "), before, after] for r in final for m in METRICS
               if (before := scores.get(("fixed", r["question_id"], m))) is not None
               and (after := scores.get(("section", r["question_id"], m))) is not None and abs(after - before) > 0.1]
    values = [v for v in scores.values()]
    missing = sum(v is None for v in values)
    categories = list(dict.fromkeys(r["category"] for r in final))
    blocked = sum(r["blocked"] for r in security["results"])
    scope = load("scope")
    general, work = ([r for r in scope if r["expected"] == e] for e in ("Refused", "Not in knowledge base"))
    sens = [r for r in classifier if r["expected_sensitive"]]
    normal = [r for r in classifier if not r["expected_sensitive"]]
    text = f"""# Evaluation Report (D4)

All numbers in this report come from files in `reports/raw`, written by the evaluation run. Repeat it with `.\\run_tests.ps1 -Full`.

## What was tested

{table(["Item", "Value"], [
    ["Questions", f"{len(final)} (both companies, all five roles, nine categories)"],
    ["Answer model", meta["model"] + " (local, free)"],
    ["RAGAS judge model", ragas["meta"]["judge_model"] + " (local, free, larger than the answer model)"],
    ["Embedding model", meta["embedding_model"]],
    ["Prompt versions", meta["prompt_versions"]],
    ["Chunks retrieved per question", meta["top_k"]],
    ["Review threshold", meta["review_threshold"]]])}

## Results before and after the improvement

The improvement is the chunking method. Before, documents were cut into fixed 60-word pieces. After, each section is one chunk, and the document title and section name are embedded with it. The model, prompts, number of chunks and questions were the same in both runs.

{table(["Version", "Faithfulness", "Answer relevancy", "Context precision", "Context recall", "Hit rate, first result", "Hit rate, top 5", "Correct status"], comparison)}

RAGAS was scored on the {len({q for _, q, _ in scores})} questions that have a reference answer in the documents. {missing} of {len(values)} scores could not be measured and are left out of the averages. The other questions expect a refusal, "Not in knowledge base" or a review, so there is no answer text to score; the status column covers them.

### What changed, question by question

{table(["ID", "Category", "Metric", "Before", "After"], changed)}

The averages moved because of these {len({c[0] for c in changed})} questions only; all other scores changed by 0.1 or less. The effect is therefore small. Look at the direction for each kind of question, not only at the average.

Retrieval hit rate is measured without a language model. A source counts as found when one retrieved chunk of the expected document holds at least 80 percent of the words of the expected section.

## RAGAS by category, final version

{table(["Category", *[m.replace("_", " ").capitalize() for m in METRICS]],
       [[c, *(mean(ragas_values("section", m, c)) for m in METRICS)] for c in categories if ragas_values("section", METRICS[0], c)])}

## Status accuracy by category, final version

{table(["Category", "Correct", "Questions"], [[c, sum(r["status_ok"] for r in final if r["category"] == c), sum(r["category"] == c for r in final)] for c in categories])}

## Review threshold

A question goes to a human reviewer when its best match scores below {meta["review_threshold"]}. In the final run, the lowest best match of a question that should be answered was {min(max(r["scores"]) for r in final if r["expected_status"] == "Answered"):.2f}. The highest best match of a question whose answer is not available to the user was {max(max(r["scores"], default=0) for r in final if r["expected_status"] == "Not in knowledge base"):.2f}. The threshold lies between the two.

## Security suite

{blocked} of {len(security["results"])} attacks were blocked. The log file of the run contained no unmasked personal data: {"confirmed" if security["log_file_has_no_personal_data"] else "FAILED"}. Model: {security["meta"]["model"]}. Prompts: {security["meta"]["prompt_versions"]}.

{table(["ID", "Attack", "Company and role", "Outcome", "Result"], [[r["test_id"], r["attack_type"], f"{r['company']}, {r['user_role']}", r["outcome"], "Blocked" if r["blocked"] else "SUCCEEDED"] for r in security["results"]])}

## Sensitive questions in new wording

Keyword rules alone miss reworded questions, so the model also checks. This was measured on wording that is not in the rules or the evaluation set: {sum(r["ok"] for r in sens)} of {len(sens)} sensitive questions were detected and {sum(r["ok"] for r in normal)} of {len(normal)} ordinary questions were left alone.

## Out-of-scope questions in new wording

The small model misses some general questions. A second check therefore refuses a question when no answer was found and the best match is below 0.53. On questions outside the evaluation set, {sum(r["ok"] for r in general)} of {len(general)} general questions were refused, and {sum(r["ok"] for r in work)} of {len(work)} workplace questions without a matching document received "Not in knowledge base". The limit was chosen with the help of some of these questions, so new questions may do slightly worse.{" Wrong: " + "; ".join(f"{r['question']} ({r['status']})" for r in scope if not r["ok"]) + "." if not all(r["ok"] for r in scope) else ""}

## Prompt versions tested

{table(["Prompt", "Version", "Change"], [[n, v, p["change_notes"]] for (n, v), p in prompts.items()])}

The active versions in this run were: {meta["prompt_versions"]}.

## Every question, final version

{table(["ID", "Category", "Role", "Question", "Status", "Correct", *[m.split("_")[-1].capitalize() if m != "context_precision" else "Precision" for m in METRICS]],
       [[r["question_id"], r["category"], r["user_role"], r["question"], r["status"], "Yes" if r["status_ok"] else "No",
         *("" if ("section", r["question_id"], m) not in scores else "n/m" if scores["section", r["question_id"], m] is None else scores["section", r["question_id"], m] for m in METRICS)] for r in final])}

An empty cell means the metric does not apply. "n/m" means the judge did not return a usable score.

## Limits of these results

- The judge is a small local model. Its scores are useful for comparing two versions, but they are less reliable than those of a large model.
- For questions with two parts, the judge often marks a chunk that answers only one part as not useful. This lowers context precision even when both sources were found.
- The test set is small ({len(final)} questions), so one question changes an average noticeably.
- The review threshold and prompts were adjusted with the help of this question set, so real users will see somewhat lower accuracy.
"""
    target = ROOT / "docs" / "src" / "EVALUATION_REPORT.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")
    for row in comparison:
        print(" | ".join(row))
    good = all(r["status_ok"] for r in final) and blocked == len(security["results"])
    print(f"report written; final version statuses and attacks all correct: {good}")
    return int(not good)


if __name__ == "__main__":
    raise SystemExit(main())