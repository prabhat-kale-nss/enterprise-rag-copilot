"""First-time setup: create .env with random secrets, download the free local models and generate the data."""

import hashlib
import secrets
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
LLAMA = "https://github.com/ggml-org/llama.cpp/releases/download/b13793/llama-b13793-bin-win-vulkan-x64.zip"
HF = "https://huggingface.co/Qwen/{0}-GGUF/resolve/main/{1}"
FILES = {
    "dl/llama-vulkan.zip": (LLAMA, "28b10b5de1dda70fd482254c165fc43b081ff696482aab792651de31e6ef547d"),
    "models/qwen2.5-1.5b-instruct-q4_k_m.gguf": (
        HF.format("Qwen2.5-1.5B-Instruct", "qwen2.5-1.5b-instruct-q4_k_m.gguf"), "6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e"),
    "models/qwen2.5-3b-instruct-q4_k_m.gguf": (
        HF.format("Qwen2.5-3B-Instruct", "qwen2.5-3b-instruct-q4_k_m.gguf"), "626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d"),
}


def make_env() -> None:
    target = ROOT / ".env"
    if target.exists():
        print(".env already exists: kept")
        return
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    for name in ("JWT_SECRET", "API_KEY_RETAIL", "API_KEY_LOGISTICS"):
        text = text.replace(f"{name}=\n", f"{name}={secrets.token_hex(32)}\n")
    target.write_text(text, encoding="utf-8")
    print(".env created with new random secrets")


def download(name: str, url: str, sha256: str) -> Path:
    path = RUNTIME / name
    if path.exists():
        print(f"{name}: already downloaded")
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    part, digest = path.with_suffix(path.suffix + ".part"), hashlib.sha256()
    with urllib.request.urlopen(url) as res, part.open("wb") as out:
        total, done = int(res.headers.get("Content-Length", 0)), 0
        while block := res.read(1 << 20):
            out.write(block)
            digest.update(block)
            done += len(block)
            print(f"\r{name}: {done >> 20} of {total >> 20} MB", end="", flush=True)
    print()
    if digest.hexdigest() != sha256:
        part.unlink()
        raise SystemExit(f"{name}: the download is damaged. Run setup.ps1 again.")
    part.rename(path)
    return path


def main() -> None:
    make_env()
    with_judge = "--with-judge" in sys.argv
    for name, (url, digest) in FILES.items():
        if "3b" in name and not with_judge:
            continue  # only needed to repeat the RAGAS scoring
        path = download(name, url, digest)
        if path.suffix == ".zip" and not (RUNTIME / "llama-vulkan").exists():
            zipfile.ZipFile(path).extractall(RUNTIME / "llama-vulkan")
    sys.path.insert(0, str(ROOT))
    from datagen.generate import main as generate

    print("Generated data:", generate())
    from backend.app.vectorstore import embedder

    embedder.query("warm up")
    print("Setup is complete. Start everything with: .\\start.ps1")


if __name__ == "__main__":
    main()