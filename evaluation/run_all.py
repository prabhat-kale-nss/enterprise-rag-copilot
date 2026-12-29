"""One command for all checks. Independent parts run at the same time.

python -m evaluation.run_all          lint, unit, API and access tests, regression subset, attacks (offline)
python -m evaluation.run_all --full   the same, then the full evaluation, attacks, RAGAS and the report
"""

import argparse
import os
import subprocess
import sys
import time

from scripts import model_server

from .common import ROOT

LOGS = ROOT / "reports" / "logs"


def together(parts: dict[str, list[str]]) -> bool:
    """Run each part as its own process with its own storage. Output goes to reports/logs."""
    LOGS.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    jobs, ok = {}, True
    for name, args in parts.items():
        out = (LOGS / f"{name}.txt").open("w", encoding="utf-8")
        jobs[name] = (subprocess.Popen([sys.executable, *args], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, env=env), out)
    for name, (process, out) in jobs.items():
        code = process.wait()
        out.close()
        lines = [x for x in (LOGS / f"{name}.txt").read_text(encoding="utf-8").splitlines() if x.strip()]
        print(f"{'PASS' if code == 0 else 'FAIL'}  {name:18} {lines[-1] if lines else ''}", flush=True)
        ok = ok and code == 0
    return ok


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    full, started = ap.parse_args().full, time.time()
    pytest = ["-m", "pytest", "--tb=short", "-p", "no:cacheprovider"]
    ok = together({"prepare_section": ["-m", "evaluation.prepare"], "lint": ["-m", "ruff", "check", "."],
                   **({"prepare_fixed": ["-m", "evaluation.prepare", "--strategy", "fixed"]} if full else {})})
    ok &= together({
        "unit_tests": [*pytest, "backend/tests/test_unit.py"], "api_tests": [*pytest, "backend/tests/test_api.py"],
        "access_retail": [*pytest, "backend/tests/test_access.py", "-k", "not log."],
        "access_logistics": [*pytest, "backend/tests/test_access.py", "-k", "log."],
        "regression": ["-m", "evaluation.answers", "--regression"],
        "security_offline": ["-m", "evaluation.security", "--offline"]})
    if full:
        server = model_server.start("answers")
        try:
            ok &= together({"answers_section": ["-m", "evaluation.answers"], "security": ["-m", "evaluation.security"],
                            "answers_fixed": ["-m", "evaluation.answers", "--strategy", "fixed"]})
            ok &= together({"classifier": ["-m", "evaluation.classifier"]})
        finally:
            if server:
                server.terminate()
                server.wait()
        judge = model_server.start("judge")
        try:
            ok &= together({"ragas": ["-W", "ignore", "-m", "evaluation.ragas_scores"]})
        finally:
            if judge:
                judge.terminate()
        ok &= together({"report": ["-m", "evaluation.report"]})
    print(f"\n{'ALL CHECKS PASSED' if ok else 'SOME CHECKS FAILED: see reports/logs'} in {time.time() - started:.0f} s")
    return int(not ok)


if __name__ == "__main__":
    raise SystemExit(main())