"""R3 prototype (COP-32): LangGraph owns the loop, a Pydantic AI agent decides each step.

    python docs/research/r3_prototype.py "Remind me to submit the retro in 30 minutes"
    python docs/research/r3_prototype.py --provider groq "..."     # needs GROQ_API_KEY
    python docs/research/r3_prototype.py --structured "..."        # Answer model as final output

Tools are typed (Pydantic) and declared to the model with ExternalToolset, so the agent stops at
every tool call and the graph runs it. ACTION tools pause on interrupt() until the user confirms.
The final answer is plain text (recommended, section 5.2 of R3); --structured makes it an `Answer`
model instead, which looped to the step limit on both local models.
"""
import os, sys
from typing import Any, Optional, TypedDict
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
from pydantic import BaseModel, Field
from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, ExternalToolset, ToolDefinition
from pydantic_ai.messages import ModelMessagesTypeAdapter as Msgs
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

class Reminder(BaseModel):
    """Create a reminder for the user."""
    text: str = Field(description="What to remind the user about")
    minutes: int = Field(ge=1, le=1440, description="Minutes from now")

class Answer(BaseModel):  # structured final output (--structured)
    answer: str
    used_tools: list[str] = []

TOOLS = {"create_reminder": (Reminder, "action", lambda r: f"Reminder set: '{r.text}' in {r.minutes} min.")}
TOOL_DEFS = [ToolDefinition(name=n, description=s.__doc__, parameters_json_schema=s.model_json_schema())
             for n, (s, _, _) in TOOLS.items()]

def make_model(provider: str):
    if provider == "groq":  # swapping provider = swapping this object; the graph does not change
        return OpenAIChatModel("openai/gpt-oss-20b", provider=OpenAIProvider(
            base_url="https://api.groq.com/openai/v1", api_key=os.environ.get("GROQ_API_KEY", "")))
    return OpenAIChatModel(os.environ.get("OLLAMA_MODEL", "qwen2.5:7b"),
                           provider=OpenAIProvider(base_url="http://localhost:11434/v1", api_key="ollama"))

class State(TypedDict):  # plain JSON only, so the checkpointer can save and resume it
    query: str
    messages: list
    pending: list
    results: dict
    answer: Optional[dict]
    steps: int

def build(provider="ollama", max_steps=4, structured=False):
    agent = Agent(make_model(provider), output_type=[Answer if structured else str, DeferredToolRequests],
                  toolsets=[ExternalToolset(TOOL_DEFS)], instructions="You are a study copilot. Use tools for actions.")

    def agent_node(s: State):
        history = Msgs.validate_python(s["messages"]) if s["messages"] else None
        run = agent.run_sync(None if history else s["query"], message_history=history,
                             deferred_tool_results=DeferredToolResults(calls=s["results"]) if s["results"] else None)
        out = run.output
        done = not isinstance(out, DeferredToolRequests)
        if done:
            answer = out.model_dump() if isinstance(out, Answer) else {"answer": out}
            get_stream_writer()({"text": answer["answer"]})  # UI: graph.stream(stream_mode="custom")
        return {"messages": Msgs.dump_python(run.all_messages(), mode="json"), "steps": s["steps"] + 1,
                "results": {}, "answer": answer if done else None,
                "pending": [] if done else [{"id": c.tool_call_id, "name": c.tool_name, "args": c.args_as_dict()}
                                            for c in out.calls]}

    def tools_node(s: State):
        results = {}
        for call in s["pending"]:
            schema, risk, fn = TOOLS[call["name"]]
            args = schema.model_validate(call["args"])
            if risk == "action" and not interrupt({"tool": call["name"], "args": args.model_dump()}):
                results[call["id"]] = "The user declined, do not retry."
            else:
                results[call["id"]] = fn(args)
        return {"results": results, "pending": []}

    def route(s: State):
        return "tools" if s["pending"] and s["steps"] < max_steps else END

    g = StateGraph(State)
    g.add_node("agent", agent_node); g.add_node("tools", tools_node)
    g.add_edge(START, "agent"); g.add_conditional_edges("agent", route, ["tools", END]); g.add_edge("tools", "agent")
    return g.compile(checkpointer=InMemorySaver())

if __name__ == "__main__":
    provider = "groq" if "--provider" in sys.argv else "ollama"
    graph, cfg = build(provider, structured="--structured" in sys.argv), {"configurable": {"thread_id": "demo"}}
    inp: Any = {"query": sys.argv[-1], "messages": [], "pending": [], "results": {}, "answer": None, "steps": 0}
    while True:
        for mode, chunk in graph.stream(inp, cfg, stream_mode=["custom", "updates"]):
            if mode == "custom": print("streamed:", chunk["text"])
            elif "__interrupt__" in chunk: print("confirm?", chunk["__interrupt__"][0].value)
        state = graph.get_state(cfg)
        if not state.next: break
        inp = Command(resume=(os.environ.get("R3_CONFIRM") or input("y/n> ")).strip().lower() == "y")
    print(state.values["answer"], "| steps:", state.values["steps"])
