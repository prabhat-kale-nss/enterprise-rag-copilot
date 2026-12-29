# Project Setup and Usage Guide

This guide takes you from an empty computer to a running Enterprise RAG Copilot. Commands are for Windows PowerShell and can be copied as they are.

## 1. What you need

| Item | Details |
| --- | --- |
| Computer | Windows 10 or 11 with 8 GB of memory or more. About 3 GB must be free |
| Disk space | About 5 GB |
| Python | Version 3.13 from python.org. Select "Add python.exe to PATH" during installation |
| Browser | Chrome or Edge |
| Internet | Needed only for the first setup |

Docker, Kubernetes, Node and a paid AI account are not needed.

## 2. Install

1. Open VS Code. Choose File, Open Folder and select the project folder.
2. Choose Terminal, New Terminal.
3. Run these two commands:

```
Set-ExecutionPolicy -Scope Process Bypass
.\setup.ps1
```

The first command lets this terminal window run the project scripts. The second one installs the packages, creates the `.env` file, downloads the AI model and generates the data. It ends with "Setup is complete".

## 3. Configuration

Settings are in the `.env` file. Setup fills it with random secrets. Do not share this file or add it to Git.

| Setting | Meaning |
| --- | --- |
| `DEMO_PASSWORD` | Password of all demo accounts |
| `JWT_SECRET` | Signs the sign-in tokens |
| `API_KEY_RETAIL`, `API_KEY_LOGISTICS` | Keys of the two service clients |
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | Address, name and key of the model. Any OpenAI-compatible service works |
| `QDRANT_URL` | Empty for the built-in vector store, or the address of a Qdrant server |
| `TOP_K` | Number of chunks retrieved for each question |
| `REVIEW_THRESHOLD` | Answers with a lower best match go to a reviewer |
| `SCOPE_THRESHOLD` | A question without an answer and with a lower best match is refused as out of scope |
| `MAX_RETRIES` | How often a rejected draft is written again |

The password and keys are stored when the application starts for the first time. After changing them, run `.\reset_demo.ps1`.

## 4. Generate the data

Setup does this for you. To do it again:

```
.\generate_data.ps1
```

It creates 96 documents (112 files with all versions), 42 users, 2 service clients, 37 evaluation questions and 16 attacks in the `data` folder. The result is always identical.

## 5. Start and stop

```
.\start.ps1
```

Wait for "Everything is running". Keep the window open while you work. Press Ctrl+C in it to stop.

| Application | Address |
| --- | --- |
| Production frontend | http://localhost:3000 |
| Streamlit demo | http://localhost:8501 |
| API documentation | http://localhost:8000/docs |
| Backend | http://localhost:8000/api/v1 |
| Health check | http://localhost:8000/api/v1/health |

## 6. Demo accounts

The password of every account is `Northwind-Demo-2026`.
| Role | Northwind Retail | Northwind Logistics |
| --- | --- | --- |
| Employee | `ret.hr.employee` | `log.hr.employee` |
| Manager | `ret.hr.manager` | `log.hr.manager` |
| Department Admin | `ret.hr.admin` | `log.hr.admin` |
| Reviewer | `ret.hr.reviewer` | `log.hr.reviewer` |
| Auditor | `ret.hr.auditor` | `log.hr.auditor` |

User IDs follow the pattern company, department, role. Departments are `hr`, `finance`, `it`, `operations` and `legal`. Reviewers and Auditors exist for `hr`, `legal` and `finance`.

## 7. What each role can do

| Role | Ask questions | Managers-only documents | Change documents | Review queue | Audit and monitoring |
| --- | --- | --- | --- | --- | --- |
| Employee | Yes | No | No | No | No |
| Manager | Yes | Own department | No | No | No |
| Department Admin | Yes | Own department | Own department | No | No |
| Reviewer | No | No | No | Own company | No |
| Auditor | No | No | No | No | Own company |

Nobody can see anything of the other company.

## 8. Manage documents

1. Sign in at http://localhost:3000 as a Department Admin, for example `ret.hr.admin`.
2. Select Documents.
3. **Upload:** fill in the title, access level and file, then select Upload. PDF, DOCX, Markdown and HTML files up to 5 MB are allowed.
4. **Update:** select Update in the row of the document, choose the new file and select Save new version. The old content can no longer be found.
5. **Delete:** select Delete in the row and confirm. All chunks of the document are removed.

Uploading the same file again creates no new embeddings. A version with a future "Effective from" date is used only from that date.

## 9. Use the API

```
$base = "http://localhost:8000/api/v1"
$login = Invoke-RestMethod "$base/auth/login" -Method Post -ContentType "application/json" `
  -Body '{"user_id":"ret.hr.employee","password":"Northwind-Demo-2026"}'
$headers = @{ Authorization = "Bearer $($login.access_token)" }
Invoke-RestMethod "$base/chat" -Method Post -Headers $headers -ContentType "application/json" `
  -Body '{"question":"How many days of paid annual leave do full-time employees receive?"}'
```

A service client sends the header `X-API-Key` with a key from `.env` instead. It sees only All staff documents of its company. All endpoints are listed at http://localhost:8000/docs.

## 10. Test

```
.\run_tests.ps1
```

This runs the lint check, unit tests, API tests, access-control tests for all users, an evaluation subset and all attacks. It takes about two minutes and does not touch your demo data. For CI and speed, these checks use a simple offline text matcher instead of the AI model. Details are in `reports\logs`.

The application creates five more datasets while it runs: chunks, conversations, reviews, feedback and the audit log. To save them as files in `reports\app_datasets`, stop the application and run:

```
.\.venv\Scripts\python.exe -m scripts.export_records
```

## 11. Full evaluation and security tests

Stop the application first, because the evaluation needs the memory.

```
.\setup.ps1 -WithJudge
.\run_tests.ps1 -Full
```

The first command downloads the larger judge model (2 GB) once. The second one asks all 37 questions with the real model, runs the 16 attacks, scores the answers with RAGAS and writes the evaluation report. RAGAS makes several hundred model calls. Plan 40 to 60 minutes without a dedicated graphics card. Scores that are still valid are reused.

## 12. Change a prompt

Prompt versions are never edited. Write the new text to a file and create a new version:

```
.\.venv\Scripts\python.exe -m scripts.new_prompt_version generate_answer --system-file new_text.txt --notes "Why it changed"
```

Restart the application to use it, and run the full evaluation.

## 13. Docker and Kubernetes

The files are ready but have **not been run**, because Docker and Kubernetes are not installed on the development computer.

| File | Content |
| --- | --- |
| `docker-compose.yml` | Whole system with one command |
| `deploy\docker` | Dockerfiles and web server settings |
| `deploy\k8s` | Kubernetes files for all services |
| `deploy\README.md` | Commands, including the test for deliverable D6 |

## 14. Problems and solutions

| Problem | Solution |
| --- | --- |
| "Running scripts is disabled on this system" | Run `Set-ExecutionPolicy -Scope Process Bypass` in the same window |
| "is already running on port" | Close the other start window, or press Ctrl+C in it |
| "The server cannot be reached" in the browser | Check that the start window is still open |
| The first answer is slow | The model warms up. Ask one question before a demonstration |
| "Too many requests" | Wait one minute |
| Everything should be as on the first day | Stop the application and run `.\reset_demo.ps1` |
| A service does not start | Read `runtime\services.log` and `runtime\model_answers.log` |