import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Dict, Optional, Type

from pydantic import BaseModel, Field


class ToolRisk(str, Enum):
    """Classification of tool action risk per PRD §4.3."""
    READ_ONLY = "read_only"
    ACTION = "action"


class SearchKnowledgeBaseInput(BaseModel):
    query: str = Field(description="Search keyword or query to look up in project documentation.")


class CalculateTokenBudgetInput(BaseModel):
    prompt_tokens: int = Field(default=0, ge=0, description="Estimated or actual input prompt tokens.")
    completion_tokens: int = Field(default=0, ge=0, description="Estimated or actual generated output tokens.")
    cost_per_1k: float = Field(default=0.002, gt=0, description="Cost per 1,000 tokens in USD.")


class GetSystemHealthInput(BaseModel):
    pass


class ToolRegistry:
    """Registry of deterministic tools accessible by the LangGraph agent."""

    # Built-in mock knowledge base representing project docs
    _KNOWLEDGE_BASE = {
        "rag": "Retrieval-Augmented Generation (RAG) grounds LLM outputs on external context to minimize hallucinations.",
        "langgraph": "LangGraph is a library for building stateful, multi-actor applications with LLMs using cyclic graphs.",
        "rate_limit": "The Ollama client enforces a 5 calls per minute sliding-window rate limit.",
        "token_economics": "Model costs scale with prompt + completion tokens. Budget model assumes 1.3 tokens per word.",
        "guardrails": "Defensive system prompts and heuristic validators verify latency, token usage, and jailbreak resistance.",
        "models": "Recommended stack: qwen2.5:7b (chat), llama3.2:3b (fast), nomic-embed-text (embeddings)."
    }

    TOOL_SCHEMAS = {
        "search_knowledge_base": {
            "schema": SearchKnowledgeBaseInput,
            "risk": ToolRisk.READ_ONLY,
            "description": "Search project documentation, architecture facts, and sprint guidelines."
        },
        "calculate_token_budget": {
            "schema": CalculateTokenBudgetInput,
            "risk": ToolRisk.READ_ONLY,
            "description": "Calculate token cost economics for LLM calls based on prompt and completion token counts."
        },
        "get_system_health": {
            "schema": GetSystemHealthInput,
            "risk": ToolRisk.READ_ONLY,
            "description": "Inspect health status, memory backend, and active graph status of copilot components."
        }
    }

    @classmethod
    def search_knowledge_base(cls, query: str) -> str:
        """Search project documentation and architecture facts."""
        q_lower = query.lower()
        matched = []
        for key, value in cls._KNOWLEDGE_BASE.items():
            if key in q_lower or any(word in value.lower() for word in q_lower.split()):
                matched.append(f"[{key.upper()}]: {value}")
        
        if matched:
            return "\n".join(matched)
        return "No direct matches found in knowledge base. Consult project documentation."

    @classmethod
    def calculate_token_budget(cls, prompt_tokens: int = 0, completion_tokens: int = 0, cost_per_1k: float = 0.002) -> str:
        """Calculate token cost economics for LLM calls."""
        total_tokens = prompt_tokens + completion_tokens
        cost = (total_tokens / 1000.0) * cost_per_1k
        return json.dumps({
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
            "estimated_cost_usd": round(cost, 6)
        })

    @classmethod
    def get_system_health(cls, client: Optional[Any] = None) -> str:
        """Inspect health status of copilot components using real Ollama health check."""
        try:
            if client is None:
                from core.llm.client import OllamaClient
                client = OllamaClient()
            health = client.check_health()
            ollama_status = health.get("status", "OFFLINE")
            model_available = health.get("model_available", False)
            latency_ms = health.get("latency_ms", 0.0)
            err = health.get("error")
        except Exception as e:
            ollama_status = "OFFLINE"
            model_available = False
            latency_ms = 0.0
            err = str(e)

        return json.dumps({
            "ollama_status": ollama_status,
            "model_available": model_available,
            "health_latency_ms": latency_ms,
            "rate_limit_policy": "5 calls/min",
            "active_graph": "LangGraph StateGraph v2.0",
            "memory_backend": "In-Memory Typed State",
            "model_provider": "OllamaClient (Native Metrics)",
            "error": err
        })

    @classmethod
    def execute(cls, tool_name: str, **kwargs) -> str:
        """Dispatch tool by name with parameter normalization."""
        clean_name = tool_name.strip().lower()
        if clean_name in ["search_knowledge_base", "kb_search", "search"]:
            query = kwargs.get("query", kwargs.get("arg", ""))
            return cls.search_knowledge_base(query)
        elif clean_name in ["calculate_token_budget", "calculate_budget", "token_cost"]:
            prompt_t = int(kwargs.get("prompt_tokens", 0))
            comp_t = int(kwargs.get("completion_tokens", 0))
            cost_rate = float(kwargs.get("cost_per_1k", 0.002))
            return cls.calculate_token_budget(prompt_t, comp_t, cost_rate)
        elif clean_name in ["get_system_health", "system_health", "status"]:
            client = kwargs.get("client")
            return cls.get_system_health(client=client)
        else:
            return f"Error: Tool '{tool_name}' not recognized. Available tools: search_knowledge_base, calculate_token_budget, get_system_health"


@dataclass(frozen=True)
class ToolSpec:
    """A tool the agent can call: typed input, risk level, description for the model, function.

    The graph validates the model's arguments with `schema` before calling `func(**args)`, and an
    ACTION tool waits for the user's confirmation first (PRD 4.3).
    """
    schema: Type[BaseModel]
    risk: ToolRisk
    description: str
    func: Callable[..., str]
    # For ACTION tools: turn typed names into IDs before the user is asked to approve, so the card
    # shows what will really change. Returns (args, {arg: "Name [id]"}, error message or None).
    resolve: Optional[Callable[[dict], tuple]] = None


def default_tools(include_legacy: bool = True) -> Dict[str, ToolSpec]:
    """The tools the copilot graph offers the model.
    Includes the Bicholia workspace tools (COP-58) and legacy project tools.
    """
    funcs = {
        "search_knowledge_base": ToolRegistry.search_knowledge_base,
        "calculate_token_budget": ToolRegistry.calculate_token_budget,
        "get_system_health": lambda: ToolRegistry.get_system_health(),
    }
    tools = {}
    if include_legacy:
        tools.update({
            name: ToolSpec(meta["schema"], meta["risk"], meta["description"], funcs[name])
            for name, meta in ToolRegistry.TOOL_SCHEMAS.items()
        })
    from core.tools.workspace_tools import build_workspace_tools
    tools.update(build_workspace_tools())
    return tools
