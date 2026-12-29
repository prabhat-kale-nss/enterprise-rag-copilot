# Enterprise RAG Copilot

A copilot that answers employees' questions from their own company's documents. Every answer names its document, section and version. Two companies, Northwind Retail and Northwind Logistics, share the system and can never see each other's content.

It runs on a normal Windows computer. It is free, needs no account with an AI provider and does not need Docker.

## Set up (once)

You need Windows 10 or 11, Python 3.13, about 5 GB of free disk space, 3 GB of free memory and an internet connection for the first setup. Node is not needed.

Open the project folder in VS Code, open a terminal (Terminal, New Terminal) and run:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\setup.ps1
```

This installs the packages, creates `.env` with random secrets, downloads the local AI model (about 1.1 GB) and generates all data.

## Start

```powershell
.\start.ps1
```

Wait for "Everything is running" and keep the window open. Press Ctrl+C to stop.

| What | Address |
| --- | --- |
| Production frontend | http://localhost:3000 |
| Streamlit demo | http://localhost:8501 |
| API documentation | http://localhost:8000/docs |
| Backend | http://localhost:8000/api/v1 |

## Sign in

The password of every demo account is `Northwind-Demo-2026`. It is the `DEMO_PASSWORD` value in `.env`.
| Role | Northwind Retail | Northwind Logistics |
| --- | --- | --- |
| Employee | `ret.hr.employee` | `log.hr.employee` |
| Manager | `ret.hr.manager` | `log.hr.manager` |
| Department Admin | `ret.hr.admin` | `log.hr.admin` |
| Reviewer | `ret.hr.reviewer` | `log.hr.reviewer` |
| Auditor | `ret.hr.auditor` | `log.hr.auditor` |

Replace `hr` with `finance`, `it`, `operations` or `legal` for other departments. Reviewers and Auditors exist for `hr`, `legal` and `finance`.

## Other commands

| Command | What it does |
| --- | --- |
| `.\generate_data.ps1` | Creates all datasets and documents again, always identical |
| `.\run_tests.ps1` | Lint, unit, API and access tests, evaluation regression subset and attacks |
| `.\run_tests.ps1 -Full` | The same, plus the full evaluation, RAGAS and the report. Run `.\setup.ps1 -WithJudge` once before it |
| `.\reset_demo.ps1` | Returns the application to its first-start state. Old records are kept in a backup folder |
| `.\.venv\Scripts\python.exe -m scripts.demo_check` | Clicks through the whole demonstration in Chrome while the application is running |
| `.\.venv\Scripts\python.exe -m scripts.export_records` | Saves the records created by the application to `reports/app_datasets`. Stop the application first |
| `.\.venv\Scripts\python.exe -m scripts.make_docs` | Rebuilds the Word and PDF documents |

Stop the application before `-Full`, because both need the memory for a model.

## Where things are

| Folder | Content |
| --- | --- |
| `backend/app` | FastAPI backend: `workflow.py` (LangGraph), `vectorstore.py` (access rule), `ingestion.py`, `security.py` |
| `backend/prompts` | Versioned prompts |
| `backend/tests` | Unit, API and access-control tests |
| `frontend` | Production frontend (HTML, CSS, JavaScript) |
| `streamlit_app` | Streamlit demo |
| `datagen` | Data generator |
| `data` | Generated documents, datasets and two files for the live demonstration |
| `evaluation` | Evaluation, RAGAS scoring and security attacks |
| `reports` | Raw results, test logs and `app_datasets` (records created by the application in the demonstration run) |
| `deploy`, `docker-compose.yml` | Docker and Kubernetes files (not run yet, see `deploy/README.md`) |
| `.github/workflows/ci.yml` | CI pipeline |
| `docs` | Architecture note, evaluation report, setup guide, video guide and completion report |

`PROGRESS.md` shows the state of every requirement.