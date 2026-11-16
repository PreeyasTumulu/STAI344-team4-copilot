import re
import os
import yaml
import time
from typing import Dict, Any, Optional

from core.state import AgentState
from core.tools import ToolRegistry
from core.config import get_settings
from core.llm_client import OllamaClient

# Attempt importing LangGraph components if installed
try:
    from langgraph.graph import StateGraph, END
    LANGGRAPH_AVAILABLE = True
except ImportError:
    LANGGRAPH_AVAILABLE = False
    END = "__END__"


def load_agent_prompt(prompt_path: Optional[str] = None) -> str:
    """Load externalized system prompt to comply with prompt versioning discipline."""
    settings = get_settings()
    path = prompt_path or settings.prompt_agent_path
    abs_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", path))
    if not os.path.exists(abs_path):
        # Fallback to v1_system.yaml if v2 doesn't exist
        abs_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", settings.prompt_system_path))
    if not os.path.exists(abs_path):
        return "You are an expert AI Copilot for Software & AI Project Management."
    with open(abs_path, "r") as f:
        config = yaml.safe_load(f) or {}
        return config.get("system_prompt", "")


class CopilotGraph:
    """Cyclic Agentic Graph managing LLM reasoning, state transitions, and tool execution."""

    def __init__(self, client: Optional[Any] = None, max_steps: Optional[int] = None):
        settings = get_settings()
        self.client = client or OllamaClient(settings=settings)
        self.max_steps = max_steps or settings.max_agent_steps
        self.system_prompt = load_agent_prompt()
        self._compiled_graph = None
        if LANGGRAPH_AVAILABLE:
            try:
                self._compiled_graph = self.compile_langgraph()
            except Exception:
                self._compiled_graph = None

    def parse_tool_call(self, text: str) -> Optional[Dict[str, Any]]:
        """Parses TOOL_CALL: tool_name(arg_name="arg_val") from LLM generation."""
        match = re.search(r"TOOL_CALL:\s*([a-zA-Z0-9_]+)\((.*?)\)", text, re.DOTALL)
        if not match:
            return None
        tool_name = match.group(1).strip()
        args_raw = match.group(2).strip()
        
        args = {}
        if args_raw:
            # Simple key="value" or positional string parser
            kv_pairs = re.findall(r'([a-zA-Z0-9_]+)=["\'](.*?)["\']', args_raw)
            if kv_pairs:
                for k, v in kv_pairs:
                    args[k] = v
            else:
                args["query"] = args_raw.strip('"\'')
        return {"tool_name": tool_name, "args": args}

    def agent_node(self, state: AgentState) -> AgentState:
        """Agent Reasoning Node: Calls Ollama with current conversation state & observations."""
        state["step_count"] += 1
        
        # Build prompt incorporating state history
        history_text = "\n".join([f"{m['role']}: {m['content']}" for m in state["messages"]])
        current_prompt = f"Conversation History:\n{history_text}\nUser Query: {state['query']}\nProvide next response or TOOL_CALL."
        
        start_time = time.time()
        try:
            result = self.client.generate(current_prompt, self.system_prompt)
        except Exception as e:
            state["error"] = str(e)
            state["final_response"] = f"Agent encountered error: {e}"
            return state

        duration_ms = (time.time() - start_time) * 1000

        # Handle errors reported via standard result shape
        if isinstance(result, dict) and (result.get("ok") is False or result.get("error")):
            err_msg = result.get("error") or "Unknown generation error"
            state["error"] = err_msg
            state["final_response"] = f"Agent encountered error: {err_msg}"
            return state
        
        # Accumulate metrics
        if isinstance(result, dict) and "metrics" in result:
            m = result["metrics"]
            state["metrics"]["latency_ms"] += m.get("latency_ms", duration_ms)
            # Time to first token of the first model call: what the user waits before text starts.
            if state["metrics"].get("ttft_ms") is None and m.get("ttft_ms"):
                state["metrics"]["ttft_ms"] = m["ttft_ms"]
            state["metrics"]["prompt_tokens"] += m.get("prompt_tokens", m.get("simulated_prompt_tokens", 0))
            state["metrics"]["completion_tokens"] += m.get("completion_tokens", m.get("simulated_completion_tokens", 0))
        else:
            state["metrics"]["latency_ms"] += duration_ms

        response_text = result.get("text", "") if isinstance(result, dict) else str(result)
        tool_call = self.parse_tool_call(response_text)

        if tool_call and state["step_count"] < state["max_steps"]:
            state["tool_calls"].append(tool_call)
            state["messages"].append({"role": "assistant", "content": response_text})
        else:
            state["final_response"] = response_text
            state["messages"].append({"role": "assistant", "content": response_text})

        return state

    def tools_node(self, state: AgentState) -> AgentState:
        """Tools Execution Node: Executes requested tool and appends observation to state."""
        if not state["tool_calls"]:
            return state
        
        current_call = state["tool_calls"][-1]
        tool_name = current_call["tool_name"]
        args = current_call.get("args", {})

        observation = ToolRegistry.execute(tool_name, **args)
        
        state["tool_results"].append({
            "tool_name": tool_name,
            "args": args,
            "observation": observation
        })
        state["messages"].append({
            "role": "system",
            "content": f"Observation from {tool_name}: {observation}"
        })
        return state

    def should_continue(self, state: AgentState) -> str:
        """Conditional Edge: Routes between tools loop or termination."""
        if state.get("error"):
            return END
        if state["final_response"] is not None:
            return END
        if state["step_count"] >= state["max_steps"]:
            return END
        if state["tool_calls"] and len(state["tool_calls"]) > len(state["tool_results"]):
            return "tools"
        return END

    def run(self, query: str) -> AgentState:
        """Runs the cyclic state workflow until reaching END."""
        # Initialize typed state
        state: AgentState = {
            "query": query,
            "messages": [{"role": "user", "content": query}],
            "tool_calls": [],
            "tool_results": [],
            "final_response": None,
            "step_count": 0,
            "max_steps": self.max_steps,
            "metrics": {
                "latency_ms": 0.0,
                "ttft_ms": None,
                "prompt_tokens": 0,
                "completion_tokens": 0,
                "steps_taken": 0
            },
            "error": None
        }

        # Prefer compiled LangGraph execution when available
        if self._compiled_graph is not None:
            try:
                res = self._compiled_graph.invoke(state)
                res["metrics"]["steps_taken"] = res["step_count"]
                return res
            except Exception:
                # Graceful fallback to loop execution if invocation fails
                pass

        # Deterministic cyclic execution loop
        while True:
            state = self.agent_node(state)
            next_step = self.should_continue(state)
            if next_step == END or next_step == "__END__":
                break
            elif next_step == "tools":
                state = self.tools_node(state)

        state["metrics"]["steps_taken"] = state["step_count"]
        return state

    def compile_langgraph(self):
        """Compile as a native LangGraph StateGraph when langgraph library is present."""
        if not LANGGRAPH_AVAILABLE:
            raise ImportError("langgraph package is not installed. Use CopilotGraph.run() for runtime execution.")
        
        workflow = StateGraph(AgentState)
        workflow.add_node("agent", self.agent_node)
        workflow.add_node("tools", self.tools_node)
        
        workflow.set_entry_point("agent")
        workflow.add_conditional_edges(
            "agent",
            self.should_continue,
            {
                "tools": "tools",
                END: END
            }
        )
        workflow.add_edge("tools", "agent")
        return workflow.compile()
