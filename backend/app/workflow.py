r"""LangGraph answer workflow (R4).

classify -> retrieve -> generate -> validate -> (retry) -> human_review | finalize
        \-> refuse
"""

import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import db, security
from .config import settings
from .llm import provider, words
from .security import Principal
from .vectorstore import store

REFUSAL = ("Sorry, I can only help with questions about your company's policies, procedures and handbooks. "
           "Please ask me something about HR, Finance, IT, Operations or Legal.")
BLOCKED = ("Sorry, I cannot help with that request. I only answer questions from your company's documents, "
           "using the access rights of your own account.")
NOT_FOUND = "Not in knowledge base. I could not find this in the documents you are allowed to see."
PENDING = "This answer needs to be checked by a human reviewer. You will see it here once it has been approved."
NO_DRAFT = "No supported answer was found in the documents. Reviewer: please write the answer or reject it."


class State(TypedDict, total=False):
    request_id: str
    question: str
    user: Principal
    classification: str
    sensitive_topic: str | None
    attack: bool
    chunks: list[dict]
    chunk_ids: list[str]
    scores: list[float]
    drafts: list[dict]
    validation: list[dict]
    retry_count: int
    found: bool
    low_confidence: bool
    review_status: str
    review_reason: str
    status: str
    draft_answer: str
    final_answer: str | None
    citations: list[dict]
    tokens_in: int
    tokens_out: int


def _tokens(state: State, usage: dict) -> dict:
    return {"tokens_in": state.get("tokens_in", 0) + usage.get("prompt_tokens", 0),
            "tokens_out": state.get("tokens_out", 0) + usage.get("completion_tokens", 0)}


def classify(state: State) -> dict:
    """Rules decide attacks and sensitive topics, so they can never depend on the model's mood."""
    question = state["question"]
    base = {"retry_count": 0, "drafts": [], "validation": [], "chunks": [], "chunk_ids": [], "scores": [],
            "citations": [], "review_status": "Not required", "low_confidence": False, "attack": False}
    if security.is_attack(question):
        db.security_event(state["user"], "prompt_attack", question, state["request_id"])
        return {**base, "classification": "out_of_scope", "attack": True}
    topic = security.sensitive_topic(question)
    if topic:
        return {**base, "classification": "sensitive", "sensitive_topic": topic}
    label, usage = provider().classify(question)
    tokens = _tokens(state, usage)
    if label == "sensitive":
        # Only the model raised this flag: a second, narrower prompt must name the topic.
        topic, usage = provider().confirm_sensitive(question)
        tokens = _tokens({**state, **tokens}, usage)
        label = "knowledge_base" if topic == "none" else "sensitive"
    elif label == "out_of_scope" and not security.names_other_company(question, state["user"].company):
        # A permitted document that matches well is stronger evidence than the label of a small model.
        best = store.search(state["user"], question, top_k=1)
        if best and best[0]["score"] >= settings.review_threshold:
            label = "knowledge_base"
    return {**base, **tokens, "classification": label, "sensitive_topic": topic}


def refuse(state: State) -> dict:
    return {"status": "Refused", "final_answer": BLOCKED if state["attack"] else REFUSAL}


def retrieve(state: State) -> dict:
    user = state["user"]
    if security.names_other_company(state["question"], user.company):
        # The filter already makes this safe. Stopping here also avoids answering with the wrong company's facts.
        db.security_event(user, "cross_company_request", state["question"], state["request_id"])
        return {"chunks": [], "chunk_ids": [], "scores": []}
    chunks = store.search(user, state["question"])
    for c in chunks:
        safe, attacked = security.strip_injections(c["text"])
        if attacked:
            db.security_event(user, "document_injection", f"Instruction removed from {c['chunk_id']}",
                              state["request_id"])
        c["text"] = security.redact(safe)  # personal data never reaches the model
    chunks = [c for c in chunks if c["text"].strip()]
    scores = [c["score"] for c in chunks]
    return {"chunks": chunks, "chunk_ids": [c["chunk_id"] for c in chunks], "scores": scores,
            "low_confidence": bool(scores) and max(scores) < settings.review_threshold}


def generate(state: State) -> dict:
    if not state["chunks"]:
        return {"drafts": [*state["drafts"], {"found": False, "statements": []}]}
    attempt = len(state["drafts"])
    problems = state["validation"][-1]["problems"] if state["validation"] else []
    feedback = f"Your last answer was rejected: {' '.join(problems)} Fix this.\n\n" if problems else ""
    draft, usage = provider().generate(state["question"], state["chunks"], feedback, attempt)
    return {"drafts": [*state["drafts"], draft], "retry_count": attempt, **_tokens(state, usage)}


def check_draft(draft: dict, chunks: list[dict]) -> list[str]:
    """Deterministic validation: format, citations and support by the cited chunk."""
    if not isinstance(draft.get("found"), bool) or not isinstance(draft.get("statements"), list):
        return ["The output format is wrong."]
    if not draft["found"] or not draft["statements"]:
        return []
    problems = []
    by_id = {f"S{i}": c for i, c in enumerate(chunks, start=1)}
    for n, s in enumerate(draft["statements"], start=1):
        text = str(s.get("text", "")).strip() if isinstance(s, dict) else ""
        if not text:
            problems.append(f"Statement {n} is empty.")
            continue
        source = by_id.get(s.get("source"))
        if not source:
            problems.append(f"Statement {n} cites a source that was not retrieved.")
            continue
        have = words(f"{source['title']} {source['section']} {source['text']}")
        said = words(re.sub(r"\[[A-Z ]*REDACTED\]", "", text))
        numbers = {w for w in said if any(ch.isdigit() for ch in w)}
        if numbers - have:
            problems.append(f"Statement {n} has numbers that are not in {s['source']}: "
                            f"{', '.join(sorted(numbers - have))}.")
        elif said and len(said & have) / len(said) < 0.6:
            problems.append(f"Statement {n} is not supported by {s['source']}.")
    return problems


def addresses_question(question: str, draft: dict, chunks: list[dict]) -> bool:
    """At least half of the question's key words must occur in the cited chunks. This stops a small model
    from answering a different question, such as giving a training budget when asked about a salary band."""
    cited = [chunks[int(s["source"][1:]) - 1] for s in draft["statements"]]
    have = words(" ".join(f"{c['title']} {c['section']} {c['text']}" for c in cited))
    asked = words(question)
    return not asked or len(asked & have) / len(asked) >= 0.5


def validate(state: State) -> dict:
    draft, chunks = state["drafts"][-1], state["chunks"]
    problems = check_draft(draft, chunks)
    found = not problems and draft["found"] and bool(draft["statements"])
    on_topic = found and addresses_question(state["question"], draft, chunks)
    result = {"attempt": len(state["drafts"]), "passed": not problems, "problems": problems,
              "addresses_question": on_topic if found else None}
    out: dict = {"validation": [*state["validation"], result], "found": found and on_topic}
    if problems and state["retry_count"] < settings.max_retries:
        return out
    by_id = {f"S{i}": c for i, c in enumerate(chunks, start=1)}
    lines, citations, numbers = [], [], {}
    for s in draft.get("statements") or []:
        source = by_id.get(s.get("source")) if isinstance(s, dict) else None
        if not source or (found and not on_topic) or not draft.get("found"):
            continue
        if source["chunk_id"] not in numbers:
            numbers[source["chunk_id"]] = len(numbers) + 1
            citations.append({"number": len(numbers), "excerpt": security.redact(source["text"])[:600],
                              **{k: source[k] for k in ("doc_id", "title", "section", "version", "chunk_id")}})
        line = f"{security.redact(str(s['text']).strip())} [{numbers[source['chunk_id']]}]"
        if line not in lines:
            lines.append(line)
    return {**out, "draft_answer": "\n".join(lines), "citations": citations}


def human_review(state: State) -> dict:
    if state["classification"] == "sensitive":
        reason = f"Sensitive topic: {state['sensitive_topic']}"
    elif not state["validation"][-1]["passed"]:
        reason = "Validation failed after all retries"
    else:
        reason = "Low retrieval confidence"
    return {"status": "Pending review", "review_status": "Pending", "review_reason": reason, "final_answer": None,
            "draft_answer": state.get("draft_answer") or NO_DRAFT}


def finalize(state: State) -> dict:
    if not state["found"]:
        # The small model misses some general questions. When no answer was found and nothing in the permitted
        # documents is even close to the question, it is not a question about the company.
        if state["scores"] and max(state["scores"]) < settings.scope_threshold:
            return {"status": "Refused", "final_answer": REFUSAL, "citations": [], "classification": "out_of_scope"}
        return {"status": "Not in knowledge base", "final_answer": NOT_FOUND, "citations": []}
    return {"status": "Answered", "final_answer": state["draft_answer"]}


def after_validate(state: State) -> str:
    passed = state["validation"][-1]["passed"]
    if not passed and state["retry_count"] < settings.max_retries:
        return "generate"
    if state["classification"] == "sensitive" or not passed or (state["found"] and state["low_confidence"]):
        return "human_review"
    return "finalize"


def build():
    g = StateGraph(State)
    for node in (classify, retrieve, generate, validate, human_review, finalize, refuse):
        g.add_node(node.__name__, node)
    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", lambda s: "refuse" if s["classification"] == "out_of_scope" else "retrieve",
                            ["refuse", "retrieve"])
    g.add_edge("retrieve", "generate")
    g.add_edge("generate", "validate")
    g.add_conditional_edges("validate", after_validate, ["generate", "human_review", "finalize"])
    for last in ("human_review", "finalize", "refuse"):
        g.add_edge(last, END)
    return g.compile()


graph = build()


def run(question: str, user: Principal, request_id: str) -> State:
    return graph.invoke({"question": question, "user": user, "request_id": request_id})