"""Create a new version of a prompt (R13). Existing versions are never changed.

python -m scripts.new_prompt_version generate_answer --system-file new_text.txt --notes "Why it changed"
"""

import argparse
from pathlib import Path

from backend.app import prompts

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=["classify_question", "confirm_sensitive", "generate_answer"])
    ap.add_argument("--system-file", required=True, type=Path)
    ap.add_argument("--notes", required=True)
    args = ap.parse_args()
    version = prompts.create_version(args.name, {"system": args.system_file.read_text(encoding="utf-8")}, args.notes)
    print(f"Created {args.name}@{version}. Run the evaluation before you use it: .\\run_tests.ps1 -Full")