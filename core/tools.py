import json
import math

class ToolRegistry:
    """Registry of deterministic tools accessible by the LangGraph agent."""

    # Built-in mock knowledge base representing project docs
    _KNOWLEDGE_BASE = {
        "rag": "Retrieval-Augmented Generation (RAG) grounds LLM outputs on external context to minimize hallucinations.",
        "langgraph": "LangGraph is a library for building stateful, multi-actor applications with LLMs using cyclic graphs.",
        "rate_limit": "The CappedOllamaClient enforces a 5 calls per minute sliding-window rate limit.",
        "token_economics": "Model costs scale with prompt + completion tokens. Budget model assumes 1.3 tokens per word.",
        "guardrails": "Defensive system prompts and heuristic validators verify latency, token usage, and jailbreak resistance."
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
    def calculate_token_budget(cls, prompt_tokens: int, completion_tokens: int, cost_per_1k: float = 0.002) -> str:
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
    def get_system_health(cls) -> str:
        """Inspect health status of copilot components."""
        return json.dumps({
            "ollama_status": "ONLINE",
            "rate_limit_policy": "5 calls/min",
            "active_graph": "LangGraph StateGraph v1.0",
            "memory_backend": "In-Memory Typed State"
        })

    @classmethod
    def execute(cls, tool_name: str, **kwargs) -> str:
        """Dispatch tool by name."""
        clean_name = tool_name.strip().lower()
        if clean_name in ["search_knowledge_base", "kb_search", "search"]:
            query = kwargs.get("query", kwargs.get("arg", ""))
            return cls.search_knowledge_base(query)
        elif clean_name in ["calculate_token_budget", "calculate_budget", "token_cost"]:
            prompt_t = int(kwargs.get("prompt_tokens", 0))
            comp_t = int(kwargs.get("completion_tokens", 0))
            return cls.calculate_token_budget(prompt_t, comp_t)
        elif clean_name in ["get_system_health", "system_health", "status"]:
            return cls.get_system_health()
        else:
            return f"Error: Tool '{tool_name}' not recognized. Available tools: search_knowledge_base, calculate_token_budget, get_system_health"
