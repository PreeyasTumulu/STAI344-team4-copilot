"""F6-01 DoD metrics: run the 10 R1/R5 questions through the real model-layer clients.

Uses core.llm clients (not raw HTTP like evals/r5_cloud_latency.py), so it checks the code that
ships. Needs the keys in .env; cloud is turned on for this run only.

    python evals/f6_provider_metrics.py                 # groq and openrouter
    python evals/f6_provider_metrics.py ollama groq     # any of ollama, groq, openrouter

Not collected by pytest, because it calls real APIs (10 requests per provider).
"""
import json
import os
import statistics
import sys
import time
from collections import Counter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.append(ROOT)

from core.config import AppSettings  # noqa: E402
from core.llm import PROVIDERS  # noqa: E402

DATASET = os.path.join(ROOT, "evals", "datasets", "r5_prompts.jsonl")
SECONDS_BETWEEN_REQUESTS = 3.5  # stays under OpenRouter's 20 free requests per minute


def load_questions():
    with open(DATASET, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]
    questions = [c for c in cases if "expect_tool" not in c]
    for c in questions:
        if "messages" in c:
            # generate() takes one prompt, so flatten the multi-turn case the way the graph does.
            c["prompt"] = "\n".join(f"{m['role']}: {m['content']}" for m in c["messages"])
    return questions


def run(provider, questions):
    # Raise the app's 5-a-minute limit for the benchmark; the sleep keeps us under the provider's.
    settings = AppSettings(CLOUD_ENABLED=True, RATE_LIMIT_PER_MINUTE=60)
    client = PROVIDERS[provider](settings=settings)
    results = []
    for case in questions:
        print(f"{provider} {case['id']}", flush=True)
        result = client.generate(case["prompt"])
        if not result["ok"]:
            print(f"  failed: {result['error']}", flush=True)
        results.append(result)
        time.sleep(SECONDS_BETWEEN_REQUESTS)
    return results


def median(values, fmt="{:.2f}"):
    values = [v for v in values if v is not None]
    return fmt.format(statistics.median(values)) if values else "-"


def row(provider, results):
    ok = [r["metrics"] for r in results if r["ok"]]
    served = Counter(m["model"] for m in ok)
    errors = Counter(r["error"].split(".")[0] for r in results if not r["ok"])
    ttft = [m["ttft_ms"] / 1000 for m in ok if m["ttft_ms"] is not None]
    return (
        f"| {provider} | {', '.join(f'`{k}` x{v}' for k, v in served.items()) or '-'} | {len(ok)}/{len(results)} | "
        f"{median(ttft)} | {f'{max(ttft):.2f}' if ttft else '-'} | {median([m['latency_ms'] / 1000 for m in ok])} | "
        f"{median([m['prompt_tokens'] for m in ok], '{:.0f}')} / {median([m['completion_tokens'] for m in ok], '{:.0f}')} | "
        f"{'; '.join(f'{k} x{v}' for k, v in errors.items()) or '-'} |"
    )


def main():
    providers = sys.argv[1:] or ["groq", "openrouter"]
    questions = load_questions()
    rows = [row(p, run(p, questions)) for p in providers]
    print("\n| Provider | Served by | Answered | Median first token (s) | Slowest first token (s) "
          "| Median total (s) | Median tokens in / out | Errors |")
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(rows))


if __name__ == "__main__":
    main()
