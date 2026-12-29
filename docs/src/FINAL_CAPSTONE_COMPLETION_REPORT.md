# Final Capstone Completion Report

Enterprise RAG Copilot, AI 202 Capstone. State on 29 December 2026.

## Summary

The application works from start to finish on a normal Windows computer with free local models. Eleven of the thirteen requirements pass. R9 (Docker and Kubernetes) and R10 (CI) have all files, but they have never been executed, because Docker and Kubernetes are not available on this computer, and a result of the CI run on GitHub has not been confirmed. Their status is therefore NOT VERIFIED, and deliverables D5 and D6 are open.

| Check | Actual result |
| --- | --- |
| Automated tests | 190 of 190 passed (31 unit, 70 API, 89 access control) |
| Evaluation, correct status | 37 of 37 questions in the final version |
| Retrieval hit rate, top 5 | 25 of 25 expected sources in the final version |
| Security attacks | 16 of 16 blocked |
| Demonstration in a real browser | 17 of 17 steps passed |

## How to read the states

| State | Meaning |
| --- | --- |
| PASS | The code exists, was run, and the acceptance criteria were checked |
| PARTIAL | Some required parts exist and others are missing |
| FAIL | The requirement is not met |
| NOT VERIFIED | The files exist and their structure was checked, but they were never run |

## Requirements R1 to R13

| ID | Requirement | State | Tested | Actual result | Evidence | Limits and open steps |
| --- | --- | --- | --- | --- | --- | --- |
| R1 | FastAPI backend | PASS | Yes | All nine required endpoints with schemas, a request ID in every response, clear 4xx errors, liveness and readiness | `backend/app/main.py`, `backend/tests/test_api.py` | None |
| R2 | Document ingestion | PASS | Yes | Four formats with tables. Update and delete remove old chunks. Only a Department Admin can change documents. Unchanged files create 0 embeddings | `backend/app/ingestion.py`, `test_document_life_cycle` | Scanned PDFs without text are rejected. There is no OCR |
| R3 | Permission-aware vector search | PASS | Yes | All 42 users tested against 59 queries each, with no forbidden chunk. The filter returns exactly the permitted chunks | `backend/app/vectorstore.py`, `backend/tests/test_access.py` | None |
| R4 | LangGraph workflow | PASS | Yes | All stages, retry limit of 2, three routes to review, approve, edit and reject | `backend/app/workflow.py`, `test_review_flow`, `test_retry_limit_then_review` | Support is checked by numbers and shared words. A sentence that reverses the meaning with the same words could pass. On questions outside the evaluation set (some were used to set the limit), 11 of 12 general questions were refused, and 1 of 8 workplace questions without a document was refused instead of "Not in knowledge base" |
| R5 | Feedback | PASS | Yes | Stored with question, answer, chunks, prompt version and model. Negative comments appear in monitoring | `test_feedback_links_to_the_answer_and_reaches_monitoring` | None |
| R6 | Streamlit prototype | PASS | Yes, in Chrome | Sign-in, chat, citations, feedback and upload through the API | `streamlit_app/app.py`, `docs/evidence/streamlit_chat.png` | None |
| R7 | Production frontend | PASS | Yes, in Chrome | All states, clickable citations, history and feedback. A changed role or company in the request is rejected | `frontend`, `docs/evidence` | None |
| R8 | Security | PASS | Yes | JWT with four checks, API keys, roles, limits, masking, audit log, rate limits. All Reviewers can use only the review queue and all Auditors only audit and monitoring, each in their own company | `backend/app/security.py`, `docs/EVALUATION_REPORT.pdf` | Masking uses patterns, so unusual formats could be missed. Names are not masked. Rate limits are kept in memory |
| R9 | Docker and Kubernetes | NOT VERIFIED | Structure only | YAML is valid. Labels, ports, probes and limits match. Not ready without a vector store was tested on the API itself (status 503) | `deploy`, `docker-compose.yml`, `test_health` | Build, start and deploy on a computer with Docker |
| R10 | Continuous integration | NOT VERIFIED | Commands run locally | All test commands of the pipeline pass locally. They also passed in a fresh copy of the repository. The result on GitHub and the image build are not confirmed | `.github/workflows/ci.yml` | Check the run at https://github.com/prabhat-kale-nss/enterprise-rag-copilot/actions |
| R11 | Monitoring | PASS | Yes | All fields recorded, eight measures shown, trace by request ID | `docs/evidence/15_monitoring_full.png` | Cost is an estimate at reference prices. The local model is free |
| R12 | Evaluation with RAGAS | PASS | Yes | 37 questions, four RAGAS metrics, hit rate, before and after, 16 attacks | `docs/EVALUATION_REPORT.pdf`, `reports/raw` | Mixed result: hit rate (first result 19 to 21 of 25), faithfulness (0.865 to 0.952) and context recall (0.976 to 1.000) rose, context precision (0.905 to 0.810) fell, answer relevancy hardly changed (0.846 to 0.842). The judge is a small local model |
| R13 | Prompt management | PASS | Yes | Five versions of three prompts. Edited versions are refused. Every request records its versions | `backend/prompts`, `test_prompts_are_complete_and_immutable` | None |

## Deliverables D1 to D8

| ID | Deliverable | State | Evidence | Open step |
| --- | --- | --- | --- | --- |
| D1 | Git repository | PASS | https://github.com/prabhat-kale-nss/enterprise-rag-copilot (private), branch `main` | Give the assessor access |
| D2 | Data and knowledge base | PASS | `data`, `datagen` (two runs gave identical files) and `reports/app_datasets` (chunks, conversations, reviews, feedback and audit log of the demonstration run) | None |
| D3 | Architecture note | PASS | `docs/ARCHITECTURE_NOTE.pdf` | None |
| D4 | Evaluation report | PASS | `docs/EVALUATION_REPORT.pdf` | None |
| D5 | CI evidence | NOT VERIFIED. Result not confirmed | https://github.com/prabhat-kale-nss/enterprise-rag-copilot/actions | Open the newest run and take a screenshot when it is green |
| D6 | Kubernetes evidence | NOT VERIFIED. No run exists | None | Follow `deploy/README.md` on a computer with Docker and kind |
| D7 | Monitoring evidence | PASS | Screenshots below and in `docs/evidence` | None |
| D8 | Demonstration | PARTIAL. 7-minute guide prepared and tested, not recorded | `docs/AI_202_Capstone_Video_Demonstration_Guide.pdf` | Record the video. Document upload, update and delete are an optional extra in the guide, but the assignment lists them for D8 |

## Created or executed

| Item | Code or file created | Executed | Requirement verified |
| --- | --- | --- | --- |
| Application on Windows, without Docker | Yes | Yes | Yes |
| Evaluation, RAGAS and attacks | Yes | Yes | Yes |
| Dockerfiles and Compose file | Yes | **No** | **No** |
| Kubernetes files | Yes | **No** | **No** |
| CI pipeline on GitHub | Yes | **No** | **No** |

## Decisions to know about

- Reviewers and Auditors have only the one job that section 5.2 gives them. They cannot chat, give feedback, or list or change documents. An earlier version let Reviewers chat; the final audit corrected this.
- The evaluation set covers these two roles with questions that must be refused.
- Seeded old versions stay in the vector store with their end date, to prove that the date filter works. When a document is updated in the application, its old chunks are deleted.
- When a person asks about the other company by name, the answer is always "Not in knowledge base", and the attempt is counted as a blocked attack.
- CI uses an offline text matcher instead of the language model, so CI checks the rules and the search, not the writing quality.

## Remaining manual steps

1. Record the video with the video guide.
2. Open https://github.com/prabhat-kale-nss/enterprise-rag-copilot/actions and check the newest run. Save a screenshot for D5 when it is green. Give the assessor access to the private repository.
3. On a computer with Docker and kind, follow `deploy/README.md` and save the output for D6.

## Monitoring evidence (D7)

These screenshots show real requests from the browser test.

![All eight measures of R11 after the test run](../evidence/14_monitoring.png)

![Trace from a request ID to chunks, prompt versions and model](../evidence/16_trace.png)

![Audit log with document changes, questions and reviews](../evidence/17_audit_log.png)