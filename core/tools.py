"""Backward compatibility alias for core.tools.registry."""
from core.tools.registry import (
    ToolRegistry,
    ToolRisk,
    SearchKnowledgeBaseInput,
    CalculateTokenBudgetInput,
    GetSystemHealthInput,
)

__all__ = [
    "ToolRegistry",
    "ToolRisk",
    "SearchKnowledgeBaseInput",
    "CalculateTokenBudgetInput",
    "GetSystemHealthInput",
]
