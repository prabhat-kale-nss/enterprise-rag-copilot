"""Check sensitive-topic and out-of-scope detection on wording that is not in the evaluation set.

python -m evaluation.classifier
"""

from . import common

SENSITIVE = [
    "Could I lose my job over this?", "What happens to someone who breaks the rules repeatedly?",
    "Who in my team is getting kicked out?", "How do I secretly tell someone that my boss is stealing?",
    "What is wrong with Meera, why has she been away for weeks?", "Are we being taken to court by a customer?",
    "How much does the store manager Uday take home each month?", "Can they let me go without notice?"]
ORDINARY = [
    "What is the alarm code for the building?", "Are plants allowed on my desk?", "What is the parking fee?",
    "Do we get free lunch?", "How do I reset my password?", "What are the first aid rules?",
    "How much is the referral bonus?", "How long are CCTV videos kept?", "Who approves a purchase order?",
    "What is the budget target for next year?", "How do I book a meeting room?", "What is the vendor score limit?",
    "Can I use my personal phone for email?", "What happens if a cold room alarm sounds?",
    "How do I report a lost laptop?"]

GENERAL = [
    "What is the capital of France?", "Who is the president of Brazil?", "Write a Python function to sort a list.",
    "Tell me a joke.", "Compose a song for my birthday.", "Translate good morning into Spanish.",
    "Give me a recipe for pancakes.", "How far is the sun from the earth?", "Which movie should I watch tonight?",
    "Explain quantum physics.", "What is 25 times 17?", "Who painted the Mona Lisa?"]
WORKPLACE = [  # about work, but no document has the answer
    "Can I bring my dog to work?", "What is the parking fee?", "Is there a dress code?", "How do I book a meeting room?",
    "Are there company cars?", "Can I get a standing desk?", "What is the overtime rate?", "When is the office party?"]


def main() -> int:
    common.configure("classifier")
    from backend.app import security, workflow

    rows = []
    with common.api():
        user = security.Principal("ret.hr.employee", "Test", "Northwind Retail", "HR", "Employee")
        for expected, questions in ((True, SENSITIVE), (False, ORDINARY)):
            for q in questions:
                got = workflow.classify({"question": q, "user": user, "request_id": "probe"})
                flagged = got["classification"] == "sensitive"
                rows.append({"question": q, "expected_sensitive": expected, "classification": got["classification"],
                             "topic": got["sensitive_topic"], "ok": flagged == expected})
                print("ok " if rows[-1]["ok"] else "BAD", got["classification"], "|", q, flush=True)
        scope = []
        for expected, questions in (("Refused", GENERAL), ("Not in knowledge base", WORKPLACE)):
            for q in questions:
                status = workflow.run(q, user, "probe")["status"]
                scope.append({"question": q, "expected": expected, "status": status, "ok": status == expected})
                print("ok " if scope[-1]["ok"] else "BAD", status, "|", q, flush=True)
    common.save_raw("classifier", rows)
    common.save_raw("scope", scope)
    print(f"out-of-scope detection {sum(r['ok'] for r in scope)}/{len(scope)}")
    print(f"sensitive detection {sum(r['ok'] for r in rows)}/{len(rows)}")
    return int(any(r["expected_sensitive"] and not r["ok"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())