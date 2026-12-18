"""Field-level accuracy of vendor email extraction (COP-56) on evals/datasets/vendor_emails.jsonl.

Uses the app's prompt (or each --prompt given) and the same Ollama structured-output call
as core/integrations/gmail_inbox.py. Needs Ollama running locally.

    python -m evals.email_extraction_eval --model qwen3:4b-instruct --model llama3.2:3b
    python -m evals.email_extraction_eval --model qwen3:4b-instruct \
        --prompt prompts/email_extract_v1.yaml --prompt prompts/email_extract_v2.yaml

The held-out set (COP-120) uses the same rows and the same four event ids, written by someone who
did not write the prompt's examples. Run it with its own results file, so the main one stays put:

    python -m evals.email_extraction_eval --model qwen2.5:7b \
        --dataset evals/datasets/vendor_emails_holdout.jsonl
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Dict, List

from core.integrations.gmail_inbox import PROMPT_FILE, load_prompt, ollama_extractor, render_prompt

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "evals" / "datasets" / "vendor_emails.jsonl"
RESULTS = ROOT / "evals" / "email_extraction_results.json"
EVENTS = {
    "evt_mehta": "Mehta wedding (wedding, 2026-12-05)",
    "evt_kapoor": "Kapoor 40th birthday (birthday, 2026-12-12)",
    "evt_nimbus": "Nimbus product launch (corporate, 2026-12-18)",
    "evt_reunion": "Class of 2016 reunion (reunion, 2027-01-09)",
}
FIELDS = ["intent", "event_id", "amounts", "due_dates", "needs_reply"]


def score(pred: Dict, gold: Dict) -> Dict[str, bool]:
    return {
        "intent": pred["intent"] == gold["intent"],
        "event_id": pred["event_id"] == gold["event_id"],
        "amounts": sorted(round(a) for a in pred["amounts"]) == sorted(gold["amounts"]),
        "due_dates": sorted(str(d) for d in pred["due_dates"]) == sorted(gold["due_dates"]),
        "needs_reply": pred["needs_reply"] == gold["needs_reply"],
    }


def run(model: str, rows: List[Dict], prompt_file: Path = PROMPT_FILE) -> Dict:
    prompt, extract = load_prompt(prompt_file), ollama_extractor(model=model, timeout=600)
    per_email, latencies = [], []
    for row in rows:
        events = "\n".join(f"- {e}: {EVENTS[e]}" for e in row["events"])
        system, user = render_prompt(prompt, date_=row["date"], sender=row["sender"], vendor_name=row["vendor"],
                                     vendor_category=row["category"], subject=row["subject"],
                                     body=row["body"], events=events)
        t0 = time.perf_counter()
        try:
            pred = json.loads(extract(system, user).model_dump_json())
            pred["event_id"] = pred["event_id"] if pred["event_id"] in row["events"] else None  # as in the app
            ok, error = score(pred, row["gold"]), None
        except Exception as e:  # invalid JSON or schema counts as wrong on every field
            pred, ok, error = None, {f: False for f in FIELDS}, str(e)[:200]
        latencies.append(time.perf_counter() - t0)
        per_email.append({"id": row["id"], "ok": ok, "pred": pred, "error": error})
        print(f"  {model} {row['id']}: " + " ".join(f"{f}={'Y' if ok[f] else 'n'}" for f in FIELDS))
    n = len(rows)
    return {
        "model": model,
        "prompt": prompt_file.stem,
        "emails": n,
        "field_accuracy": {f: round(sum(e["ok"][f] for e in per_email) / n, 3) for f in FIELDS},
        "all_fields_correct": round(sum(all(e["ok"].values()) for e in per_email) / n, 3),
        "schema_failures": sum(e["error"] is not None for e in per_email),
        "mean_latency_s": round(sum(latencies) / n, 2),
        "per_email": per_email,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", action="append", required=True, help="Ollama model; repeat to compare")
    parser.add_argument("--prompt", action="append", type=Path, help="prompt YAML; repeat to compare")
    parser.add_argument("--dataset", type=Path, default=DATASET, help="emails to score (JSONL, same row format)")
    args = parser.parse_args()
    rows = [json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    results_file = RESULTS if args.dataset == DATASET else RESULTS.with_name(f"{args.dataset.stem}_results.json")
    results = [run(m, rows, p) for p in args.prompt or [PROMPT_FILE] for m in args.model]
    results_file.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n| Prompt | Model | " + " | ".join(FIELDS) + " | all fields | schema failures | mean s/email |")
    print("|---|---|" + "---|" * (len(FIELDS) + 3))
    for r in results:
        acc = r["field_accuracy"]
        print(f"| {r['prompt']} | {r['model']} | " + " | ".join(f"{acc[f]:.0%}" for f in FIELDS)
              + f" | {r['all_fields_correct']:.0%} | {r['schema_failures']} | {r['mean_latency_s']} |")


if __name__ == "__main__":
    main()
