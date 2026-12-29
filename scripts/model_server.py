"""Start the portable llama.cpp server for the answer model (port 8090) or the RAGAS judge (port 8091)."""

import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODELS = {
    "answers": ("qwen2.5-1.5b-instruct", 8090, 12288, 3),
    "judge": ("qwen2.5-3b-instruct", 8091, 24576, 4),
}


def running(port: int, path: str = "/health") -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=3) as r:
            return r.status == 200
    except OSError:
        return False


def start(kind: str) -> subprocess.Popen | None:
    """Returns the new process, or None when the server was already running."""
    name, port, context, slots = MODELS[kind]
    if running(port):
        return None
    exe = next(iter((ROOT / "runtime").glob("llama*/**/llama-server.exe")), None) or shutil.which("llama-server")
    vulkan = ROOT / "runtime" / "llama-vulkan" / "llama-server.exe"
    exe = vulkan if vulkan.exists() else exe
    model = ROOT / "runtime" / "models" / f"{name}-q4_k_m.gguf"
    if not exe or not model.exists():
        raise SystemExit("The local model is not installed. Run setup.ps1 first.")
    log = (ROOT / "runtime" / f"model_{kind}.log").open("w")
    process = subprocess.Popen([str(exe), "-m", str(model), "--alias", name, "--host", "127.0.0.1", "--port", str(port),
                                "-ngl", "99", "-t", "4", "-c", str(context), "-np", str(slots)], stdout=log, stderr=log)
    for _ in range(240):
        if process.poll() is not None:
            raise SystemExit(f"The model server stopped. See runtime/model_{kind}.log")
        if running(port):
            return process
        time.sleep(0.5)
    process.terminate()
    raise SystemExit("The model server did not become ready in two minutes.")