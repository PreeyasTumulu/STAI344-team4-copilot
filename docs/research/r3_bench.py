"""R3 benchmark (COP-32): tool selection of the agent patterns on the same cases.

    python docs/research/r3_bench.py evals/datasets/tools.jsonl --model qwen2.5:7b --runs 2

Pattern A: Pydantic AI runs the tool loop itself (tools registered on the Agent).
Pattern B: LangGraph runs the loop; the agent only declares tools (ExternalToolset) and stops at
           each call, the graph executes it (the r3_prototype.py pattern).
The current text protocol (TOOL_CALL: regex) is pattern D; its numbers come from evals/run_evals.py.

A case passes when the expected tool was called (or no tool, for expected_tool null) and the run
ended with a non-empty text answer within the step limit.
"""
import argparse
import json
import os
import statistics
import sys
import time

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, ExternalToolset, Tool, ToolDefinition
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

from core.tools import ToolRegistry

INSTRUCTIONS = ("You are a project copilot. Call a tool when the user asks for project facts, token costs or "
                "system health; otherwise answer directly. After a tool result, answer the user in plain text.")
MAX_STEPS = 4


def model(name):
    return OpenAIChatModel(name, provider=OpenAIProvider(base_url="http://localhost:11434/v1", api_key="ollama"))


def tool_defs():
    return [ToolDefinition(name=n, description=m["description"], parameters_json_schema=m["schema"].model_json_schema())
            for n, m in ToolRegistry.TOOL_SCHEMAS.items()]


def execute(name, args):
    meta = ToolRegistry.TOOL_SCHEMAS.get(name)
    if meta is None:
        return f"Error: unknown tool {name}"
    try:
        return ToolRegistry.execute(name, **meta["schema"].model_validate(args).model_dump())
    except Exception as e:  # invalid args go back to the model as the result
        return f"Error: {e}"


def calls_in(messages):
    return [p.tool_name for m in messages for p in m.parts if type(p).__name__ == "ToolCallPart"]


def pattern_a(name):
    tools = []
    for n, m in ToolRegistry.TOOL_SCHEMAS.items():
        def run_tool(_n=n, **kwargs):
            return execute(_n, kwargs)
        schema = m["schema"].model_json_schema()
        tools.append(Tool.from_schema(run_tool, name=n, description=m["description"], json_schema=schema))
    agent = Agent(model(name), instructions=INSTRUCTIONS, tools=tools)

    def run(query):
        from pydantic_ai import UsageLimits
        r = agent.run_sync(query, usage_limits=UsageLimits(request_limit=MAX_STEPS))
        return r.output, calls_in(r.all_messages())
    return run


def pattern_b(name):
    agent = Agent(model(name), instructions=INSTRUCTIONS, output_type=[str, DeferredToolRequests],
                  toolsets=[ExternalToolset(tool_defs())])

    def run(query):
        history, results, called = None, None, []
        for _ in range(MAX_STEPS):
            r = agent.run_sync(None if history else query, message_history=history,
                               deferred_tool_results=DeferredToolResults(calls=results) if results else None)
            history = r.all_messages()
            if isinstance(r.output, str):
                return r.output, called
            results = {}
            for c in r.output.calls:
                called.append(c.tool_name)
                results[c.tool_call_id] = execute(c.tool_name, c.args_as_dict())
        return "", called
    return run


def score(case, answer, called):
    expected = case.get("expected_tool", "unset")
    if expected is None and called:
        return False
    if expected not in (None, "unset") and expected not in called:
        return False
    return bool((answer or "").strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset")
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--runs", type=int, default=1)
    args = ap.parse_args()
    cases = [json.loads(l) for l in open(args.dataset) if l.strip()]
    for label, factory in [("A agent loop", pattern_a), ("B graph loop", pattern_b)]:
        run, passed, times, errors = factory(args.model), 0, [], 0
        for _ in range(args.runs):
            for case in cases:
                start = time.perf_counter()
                try:
                    answer, called = run(case["input"])
                except Exception as e:
                    answer, called, errors = "", [f"error {type(e).__name__}"], errors + 1
                times.append(time.perf_counter() - start)
                ok = score(case, answer, called)
                passed += ok
                if not ok:
                    print(f"    {label} {case['id']}: called={called} answer={answer[:80]!r}", file=sys.stderr)
        total = len(cases) * args.runs
        print(f"{args.model:12} | {label:13} | {passed}/{total} ({100 * passed / total:.0f}%) | "
              f"median {statistics.median(times):.2f} s | errors {errors}")


if __name__ == "__main__":
    main()
