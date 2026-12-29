"""Start the whole application without Docker: model, API, production frontend and Streamlit."""

import os
import subprocess
import sys
import time

from . import model_server
from .model_server import ROOT, running

SERVICES = [
    ("API", 8000, "/api/v1/health?check=readiness", ["-m", "uvicorn", "backend.app.main:app", "--port", "8000",
                                                    "--no-access-log"]),
    ("Frontend", 3000, "/", ["-m", "scripts.serve_frontend"]),
    ("Streamlit", 8501, "/_stcore/health", ["-m", "streamlit", "run", "streamlit_app/app.py", "--server.port", "8501",
                                            "--server.address", "localhost", "--server.headless", "true",
                                            "--browser.gatherUsageStats", "false"]),
]


def main() -> None:
    os.chdir(ROOT)
    if not (ROOT / ".env").exists():
        raise SystemExit("Run setup.ps1 first.")
    for name, port, path, _ in SERVICES:
        if running(port, path):
            raise SystemExit(f"{name} is already running on port {port}. Close the other window first.")
    from backend.app.config import settings

    children, log = [], (ROOT / "runtime" / "services.log").open("w", encoding="utf-8")
    try:
        if settings.llm_provider == "openai_compatible" and "127.0.0.1:8090" in settings.llm_base_url:
            print("Starting the local AI model...", flush=True)
            children.append(("Model", model_server.start("answers")))
        for name, _, _, args in SERVICES:
            print(f"Starting {name}...", flush=True)
            children.append((name, subprocess.Popen([sys.executable, *args], stdout=log, stderr=log)))
        for name, port, path, _ in SERVICES:
            for _ in range(240):
                if running(port, path):
                    break
                if any(p and p.poll() is not None for _, p in children):
                    raise SystemExit("A service stopped. See runtime/services.log")
                time.sleep(0.5)
            else:
                raise SystemExit(f"{name} did not become ready. See runtime/services.log")
        print("\nEverything is running."
              "\n  Production frontend  http://localhost:3000"
              "\n  Streamlit demo       http://localhost:8501"
              "\n  API documentation    http://localhost:8000/docs"
              "\n  Health check         http://localhost:8000/api/v1/health"
              "\n\nKeep this window open. Press Ctrl+C to stop.", flush=True)
        while all(p is None or p.poll() is None for _, p in children):
            time.sleep(1)
        print("A service stopped. See runtime/services.log")
    except KeyboardInterrupt:
        print("Stopping...")
    finally:
        for _, p in reversed(children):
            if p and p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    main()