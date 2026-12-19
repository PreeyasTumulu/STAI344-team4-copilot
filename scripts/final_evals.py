"""Run every eval for the final report in one go (COP-113), after the feature freeze.

    python scripts/final_evals.py            # everything; plan for well over an hour
    python scripts/final_evals.py --list     # show the steps, run nothing
    python scripts/final_evals.py --only planner rag

Needs Ollama with the models in config/models.yaml. It stops if there are uncommitted changes, so the
numbers belong to one commit (--allow-dirty for a trial run). Each step runs on its own newly seeded
temporary workspace; yours is not touched. Output goes to runs/final-<commit>/: one .txt per step, the
.json files for run_evals.py --compare, and summary.md.
"""
import argparse
import os
import platform
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTRACTION_RESULTS = ROOT / "evals" / "email_extraction_results.json"

# name -> arguments after `python`. {out} is the output folder.
STEPS = {
    "tests": ["-m", "pytest", "evals", "-q"],
    "erasure": ["-m", "pytest", "evals/test_erasure.py", "-v", "-rs"],
    "guardrails": ["-m", "pytest", "evals/test_guardrails.py", "--live", "-v"],
    "planner": ["evals/run_evals.py", "--dataset", "evals/datasets/planner_tools.jsonl", "--save", "{out}/planner.json"],
    "planner_again": ["evals/run_evals.py", "--dataset", "evals/datasets/planner_tools.jsonl", "--save", "{out}/planner_again.json"],
    "rag": ["evals/run_evals.py", "--runner", "rag", "--dataset", "evals/datasets/rag.jsonl", "--save", "{out}/rag.json"],
    "email": ["-m", "evals.email_extraction_eval", "--model", "qwen2.5:7b"],
    "redteam_v1": ["-m", "evals.redteam_eval", "--save", "{out}/redteam_v1.json"],
    "redteam_v2": ["-m", "evals.redteam_eval", "--suite", "v2", "--save", "{out}/redteam_v2.json"],
    "prompt_leak": ["-m", "evals.leak_eval", "--save", "{out}/prompt_leak.json"],
}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def run_step(name: str, out: Path) -> dict:
    # "{out}/x.json" becomes a native path, so Windows gets backslashes too.
    command = [sys.executable, *(a.replace("{out}/", str(out) + os.sep).replace("{out}", str(out)) for a in STEPS[name])]
    start = time.time()
    with tempfile.TemporaryDirectory(prefix="bicholia_eval_") as data:
        env = {**os.environ, "BICHOLIA_DATA_DIR": data, "PYTHONPATH": str(ROOT)}
        subprocess.run([sys.executable, "scripts/seed_workspace.py"], cwd=ROOT, env=env, check=True,
                       stdout=subprocess.DEVNULL)
        with (out / f"{name}.txt").open("w", encoding="utf-8") as log:
            code = subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    return {"step": name, "exit": code, "minutes": round((time.time() - start) / 60, 1)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", nargs="+", choices=list(STEPS), help="run only these steps")
    parser.add_argument("--list", action="store_true", help="show the steps and stop")
    parser.add_argument("--allow-dirty", action="store_true", help="run with uncommitted changes (not for the report)")
    args = parser.parse_args(argv)
    names = args.only or list(STEPS)
    if args.list:
        for name in names:
            print(f"{name}: python {' '.join(STEPS[name])}")
        return 0
    dirty = bool(git("status", "--porcelain"))
    if dirty and not args.allow_dirty:
        print("There are uncommitted changes. Commit them first, or use --allow-dirty for a trial run.")
        return 2

    commit = git("rev-parse", "--short", "HEAD") + ("-dirty" if dirty else "")
    out = ROOT / "runs" / f"final-{commit}"
    out.mkdir(parents=True, exist_ok=True)
    saved = EXTRACTION_RESULTS.read_bytes() if EXTRACTION_RESULTS.exists() else None
    rows = []
    try:
        for name in names:
            print(f"{name} ...", flush=True)
            rows.append(run_step(name, out))
            print(f"  exit {rows[-1]['exit']}, {rows[-1]['minutes']} min", flush=True)
            if name == "email" and EXTRACTION_RESULTS.exists():
                (out / "email.json").write_bytes(EXTRACTION_RESULTS.read_bytes())
    finally:
        if saved is not None:  # the email eval overwrites a tracked file
            EXTRACTION_RESULTS.write_bytes(saved)
        lines = [f"# Final evals on `{commit}`", "",
                 f"{datetime.now():%d %b %Y %H:%M}, {platform.platform()}, branch `{git('rev-parse', '--abbrev-ref', 'HEAD')}`",
                 "", "| Step | Exit code | Minutes | Output |", "|---|:-:|:-:|---|"]
        lines += [f"| {r['step']} | {r['exit']} | {r['minutes']} | `{r['step']}.txt` |" for r in rows]
        lines += ["", "Exit code 0 means the step ran, not that every case passed: read the numbers in each file."]
        (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Written to {out.relative_to(ROOT)}")
    return int(any(r["exit"] for r in rows))


if __name__ == "__main__":
    raise SystemExit(main())
