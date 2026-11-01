"""Backward compatibility alias for core.llm.client."""
from core.llm.client import OllamaClient, RateLimitError

__all__ = ["OllamaClient", "RateLimitError"]
