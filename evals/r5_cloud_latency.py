"""R5 benchmark: first-token latency, total latency and tool calling on Groq and OpenRouter.

Run locally with GROQ_API_KEY and/or OPENROUTER_API_KEY in .env:
    python evals/r5_cloud_latency.py

Not collected by pytest, because it calls real APIs. A full run uses 15 requests per model.
"""
import json
import os
import statistics
import time

import requests
from dotenv import load_dotenv

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATASET = os.path.join(ROOT, "evals", "datasets", "r5_prompts.jsonl")
SECONDS_BETWEEN_REQUESTS = 3.5  # stays under OpenRouter's 20 free requests per minute

PROVIDERS = {
    "groq": {
        "url": "https://api.groq.com/openai/v1/chat/completions",
        "key_env": "GROQ_API_KEY",
        "models": ["openai/gpt-oss-20b", "openai/gpt-oss-120b", "qwen/qwen3.8-27b"],
    },
    "openrouter": {
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "key_env": "OPENROUTER_API_KEY",
        "models": [
            "openrouter/free",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "google/gemma-4-26b-a4b-it:free",
            "xingchen-agi/xing4.0-29b-a4b:free",
        ],
    },
}


def _tool(name, description, properties, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": properties, "required": required},
        },
    }


TOOLS = [
    _tool(
        "search_documents",
        "Search the user's indexed documents.",
        {"query": {"type": "string"}, "limit": {"type": "integer"}},
        ["query"],
    ),
    _tool(
        "calculate_token_budget",
        "Calculate the cost of a number of tokens.",
        {"prompt_tokens": {"type": "integer"}, "completion_tokens": {"type": "integer"}},
        ["prompt_tokens", "completion_tokens"],
    ),
    _tool("get_system_health", "Check whether the local copilot services are healthy.", {}, []),
    _tool(
        "open_app",
        "Open an application on the user's computer.",
        {"app_name": {"type": "string"}, "action": {"type": "string"}},
        ["app_name", "action"],
    ),
]
TOOL_SCHEMAS = {t["function"]["name"]: t["function"]["parameters"] for t in TOOLS}


def load_dataset(path=DATASET):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def run_case(url, api_key, model, case):
    """Stream one request and return first-token time, total time and any tool calls."""
    messages = case.get("messages") or [{"role": "user", "content": case["prompt"]}]
    payload = {"model": model, "messages": messages, "stream": True, "max_tokens": 1000}
    if "expect_tool" in case:
        payload["tools"] = TOOLS

    calls = {}
    served_by = None
    first_token = None
    start = time.perf_counter()
    with requests.post(
        url, json=payload, headers={"Authorization": f"Bearer {api_key}"}, stream=True, timeout=60
    ) as response:
        if response.status_code != 200:
            return {"id": case["id"], "error": f"HTTP {response.status_code}"}
        for line in response.iter_lines():
            if not line.startswith(b"data: ") or line == b"data: [DONE]":
                continue
            chunk = json.loads(line[6:])
            if chunk.get("error"):
                return {"id": case["id"], "error": str(chunk["error"].get("code", "stream error"))}
            served_by = chunk.get("model") or served_by
            for choice in chunk.get("choices", []):
                delta = choice.get("delta", {})
                if first_token is None and (delta.get("content") or delta.get("tool_calls")):
                    first_token = time.perf_counter() - start
                for call in delta.get("tool_calls") or []:
                    entry = calls.setdefault(call.get("index", 0), {"name": "", "arguments": ""})
                    function = call.get("function") or {}
                    entry["name"] += function.get("name") or ""
                    entry["arguments"] += function.get("arguments") or ""
    if first_token is None:
        return {"id": case["id"], "error": "empty response"}
    return {
        "id": case["id"],
        "ttft_s": first_token,
        "total_s": time.perf_counter() - start,
        "served_by": served_by,
        "tool_calls": list(calls.values()),
    }


def tool_case_passed(case, result):
    """Pass means the right tool, valid JSON arguments, all required keys and no invented keys."""
    calls = result.get("tool_calls", [])
    if case["expect_tool"] is None:
        return "error" not in result and not calls
    if len(calls) != 1 or calls[0]["name"] != case["expect_tool"]:
        return False
    try:
        arguments = json.loads(calls[0]["arguments"] or "{}")
    except json.JSONDecodeError:
        return False
    schema = TOOL_SCHEMAS[case["expect_tool"]]
    return set(schema["required"]) <= set(arguments) <= set(schema["properties"])


def summarize(provider, model, cases, results):
    ok = [r for r in results if "error" not in r]
    tool_cases = [(c, r) for c, r in zip(cases, results) if "expect_tool" in c]
    passed = sum(tool_case_passed(c, r) for c, r in tool_cases)
    ttft = statistics.median(r["ttft_s"] for r in ok) if ok else None
    total = statistics.median(r["total_s"] for r in ok) if ok else None
    errors = sorted({r["error"] for r in results if "error" in r})
    return (
        f"| {provider} | `{model}` | {len(ok)}/{len(results)} | "
        f"{f'{ttft:.2f}' if ttft is not None else '-'} | {f'{total:.2f}' if total is not None else '-'} | "
        f"{passed}/{len(tool_cases)} | {', '.join(errors) or '-'} |"
    )


def main():
    load_dotenv(os.path.join(ROOT, ".env"))
    cases = load_dataset()
    rows, raw = [], {}
    for provider, config in PROVIDERS.items():
        api_key = os.getenv(config["key_env"])
        if not api_key:
            print(f"Skipping {provider}: {config['key_env']} is not set.")
            continue
        for model in config["models"]:
            results = []
            for case in cases:
                print(f"{provider} {model} {case['id']}", flush=True)
                try:
                    results.append(run_case(config["url"], api_key, model, case))
                except requests.exceptions.RequestException as e:
                    results.append({"id": case["id"], "error": type(e).__name__})
                time.sleep(SECONDS_BETWEEN_REQUESTS)
            raw[f"{provider}/{model}"] = results
            rows.append(summarize(provider, model, cases, results))
    if not rows:
        return
    print("\n| Provider | Model | Answered | Median first token (s) | Median total (s) | Tool cases passed | Errors |")
    print("|---|---|---|---|---|---|---|")
    print("\n".join(rows))
    with open(os.path.join(ROOT, "evals", "r5_results.json"), "w", encoding="utf-8") as f:
        json.dump(raw, f, indent=2)


if __name__ == "__main__":
    main()
