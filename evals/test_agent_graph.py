import sys
import os
try:
    import pytest
except ImportError:
    pytest = None

# Ensure imports work from repo root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.graph import CopilotGraph
from core.graph.graph import load_agent_prompt
from core.tools import ToolRegistry
from core.state import AgentState

class MockOllamaClient:
    """Deterministic mock client for testing graph transitions and evals without live Ollama."""
    def __init__(self, responses=None):
        self.responses = responses or ["TOOL_CALL: search_knowledge_base(query=\"rag\")", "RAG is retrieval augmented generation."]
        self.call_idx = 0
        self.calls = []

    def generate(self, prompt, system_prompt=""):
        self.calls.append({"prompt": prompt, "system_prompt": system_prompt})
        resp = self.responses[min(self.call_idx, len(self.responses) - 1)]
        self.call_idx += 1
        return {
            "text": resp,
            "metrics": {
                "latency_ms": 120.5,
                "simulated_prompt_tokens": len(prompt.split()) * 2,
                "simulated_completion_tokens": len(resp.split()) * 2
            }
        }

def test_agent_prompt_loads_from_prompts_folder():
    """Verify the versioned YAML prompt loads, not the one-line fallback."""
    assert "TOOL CALL" in load_agent_prompt()

def test_tool_registry_execution():
    """Verify deterministic tools return correct factual data."""
    res_kb = ToolRegistry.execute("search_knowledge_base", query="rag")
    assert "Retrieval-Augmented Generation" in res_kb
    
    res_budget = ToolRegistry.execute("calculate_token_budget", prompt_tokens=500, completion_tokens=150)
    assert "estimated_cost_usd" in res_budget

    res_health = ToolRegistry.execute("get_system_health")
    assert "ollama_status" in res_health
    assert any(s in res_health for s in ["ONLINE", "OFFLINE", "DEGRADED"])

def test_graph_tool_loop_and_termination():
    """Verify cyclic loop: agent -> tool -> agent -> final response."""
    mock_client = MockOllamaClient([
        'TOOL_CALL: search_knowledge_base(query="rag")',
        'Based on the documentation, RAG grounds LLM outputs on external context.'
    ])
    graph = CopilotGraph(client=mock_client, max_steps=3)
    final_state = graph.run("What is RAG?")

    assert len(final_state["tool_calls"]) == 1
    assert final_state["tool_calls"][0]["tool_name"] == "search_knowledge_base"
    assert len(final_state["tool_results"]) == 1
    assert "Retrieval-Augmented Generation" in final_state["tool_results"][0]["observation"]
    assert final_state["final_response"] is not None
    assert final_state["metrics"]["steps_taken"] == 2
    assert final_state["metrics"]["latency_ms"] > 0
    assert final_state["metrics"]["prompt_tokens"] > 0

def test_infinite_loop_circuit_breaker():
    """Verify infinite loop mitigation: max_steps strictly prevents runaway token burn."""
    # Mock client that keeps requesting tools forever
    infinite_mock = MockOllamaClient(['TOOL_CALL: search_knowledge_base(query="loop")'])
    graph = CopilotGraph(client=infinite_mock, max_steps=3)
    final_state = graph.run("Loop test")

    assert final_state["step_count"] <= 3
    assert final_state["metrics"]["steps_taken"] == 3
