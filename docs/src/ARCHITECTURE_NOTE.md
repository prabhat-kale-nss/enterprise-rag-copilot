# Architecture Note (D3)

## Components

| Component | Technology | Job |
| --- | --- | --- |
| Production frontend | HTML, CSS, JavaScript | Chat, documents, review queue, monitoring, audit log |
| Streamlit demo | Streamlit | Business demo of chat, feedback and upload |
| Backend | FastAPI, Pydantic | Checks identity and input, then calls services |
| Answer workflow | LangGraph | Classify, retrieve, generate, validate, review |
| Vector store | Qdrant | Chunks with metadata, filtered vector search |
| Embeddings | BGE small, run locally with FastEmbed | Text to vectors |
| Language model | Qwen 2.5 1.5B, run locally with llama.cpp | Classification and answers |
| Records | SQLite | Users, documents, conversations, reviews, feedback, audit log |

Both frontends call the same backend under `/api/v1`. Only the backend can reach the vector store, the model and the records. The model is behind an OpenAI-compatible address, so changing three settings in `.env` switches to another provider. Qdrant runs inside the backend process on a laptop and as its own service in Kubernetes; the code is the same.

## Answer workflow

1. **Classify.** Rules find attacks and the six sensitive topics first. The model then sorts the rest into knowledge base, out of scope or sensitive. If only the model says "sensitive", a second prompt must name the topic.
2. **Retrieve.** One vector search with the access rule inside it. Instructions hidden in documents are removed and personal data is masked before the model sees the text.
3. **Generate.** The model returns JSON: short statements, each with the number of its source.
4. **Validate.** Code checks the format, that each source was retrieved, that every number appears in that source, that most words of the statement come from it, and that the answer is about the question. A failed check returns to step 3, at most two times.
5. **Route.** Sensitive questions, failed validation and low retrieval confidence go to a human reviewer. Out-of-scope questions are refused, also when only the search shows it: no answer was found and nothing in the documents is close to the question. Without an answer in the documents, the status is "Not in knowledge base".

The state holds the question, user, classification, chunk IDs, scores, drafts, validation results, retry count, review status and final answer. It is saved with every request, so an auditor can trace any answer from its request ID.

## Where access is enforced

- **Identity.** The token contains only the user ID. Company, department and role are read from the database on every request. Extra fields such as `role` in a request are rejected.
- **Retrieval.** `access_filter()` in `vectorstore.py` builds one Qdrant filter from company, effective date and access level. It is part of the search query, so forbidden chunks never reach the application.
- **Documents.** Only a Department Admin can change documents, and only in the same company and department.
- **Reviews, audit and monitoring.** Every query is limited to the user's company. Reviewers can use only the review queue, and Auditors only the audit log and monitoring. Neither can chat or open documents.

The access tests repeat this rule in separate code and compare the results for all 42 users.

## Main design choices

| Choice | Reason |
| --- | --- |
| One chunk per document section, with title and section name | A citation points to one complete section. The evaluation report shows the measured effect |
| Validation by code, not by a second model | It is fast, repeatable and cannot be talked out of its rules |
| Rules before the model for attacks and sensitive topics | The most important decisions do not depend on a small model |
| Review threshold of 0.70 | It lies between the scores of answerable and unanswerable questions in the evaluation |
| Old versions deleted on update | Stale text cannot be retrieved. A version with a future date waits, and the current one stays in force |
| Local models and SQLite | Free and easy to run. SQLite limits the backend to one replica; PostgreSQL would be the next step |