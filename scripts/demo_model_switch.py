"""Mid-term demo: the same question on the local model and on cloud models (COP-38, COP-39).

    python scripts/demo_model_switch.py                       # ollama, then groq
    python scripts/demo_model_switch.py ollama groq openrouter "your question"

Cloud is off by default, so the first run shows the "Cloud models are off" message.
Turn it on for this terminal with `$env:CLOUD_ENABLED="true"` (PowerShell) or
`export CLOUD_ENABLED=true` (bash), then run it again.

Cloud calls go through the egress gate (COP-61), so the script asks before the question is sent
to a cloud provider: y = allow once, a = always for that provider, anything else = keep it local.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import contextlib

from core.llm import PROVIDERS, get_client
from core.privacy import egress

DEFAULT_QUESTION = "In two sentences: what is a Definition of Done in Scrum?"


def _with_consent(provider, question):
    """Terminal version of the privacy prompt (R13 5.2)."""
    client = get_client(provider)
    grant = contextlib.nullcontext()
    if provider != "ollama" and getattr(client, "enabled", False) and egress.needs_consent(provider):
        answer = input(f"Send your question ({len(question)} characters) to {client.label}? "
                       "[y] allow once / [a] always / [N] keep it local: ").strip().lower()
        if answer == "a":
            egress.record(provider, egress.Decision.ALWAYS)
        elif answer == "y":
            grant = egress.allow_once(provider)
    with grant:
        return client.generate(question)


def main():
    args = sys.argv[1:]
    providers = [a for a in args if a in PROVIDERS] or ["ollama", "groq"]
    question = next((a for a in args if a not in PROVIDERS), DEFAULT_QUESTION)
    print(f"Q: {question}\n")

    for provider in providers:
        result = _with_consent(provider, question)
        m = result["metrics"]
        print(f"--- {provider} ({m['model']})")
        if not result["ok"]:
            print(f"Error: {result['error']}\n")
            continue
        print(result["text"].strip())
        ttft = f"{m['ttft_ms'] / 1000:.2f} s" if m["ttft_ms"] is not None else "-"
        print(f"\nfirst token {ttft} | total {m['latency_ms'] / 1000:.2f} s | "
              f"{m['prompt_tokens']} in / {m['completion_tokens']} out")
        if provider != "ollama":
            # Cloud notice from R5 / PRD F6: every cloud answer says where it came from.
            print(f"External API result from {get_client(provider).label} ({m['model']}). This needs an "
                  "internet connection and did not come from your local model.")
        print()


if __name__ == "__main__":
    main()
