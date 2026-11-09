"""LLM providers and routing layer."""
from typing import Optional

from core.config import AppSettings
from core.llm.base import RateLimitError
from core.llm.client import OllamaClient
from core.llm.cloud import GroqClient, OpenRouterClient

PROVIDERS = {"ollama": OllamaClient, "groq": GroqClient, "openrouter": OpenRouterClient}


def get_client(provider: str = "ollama", settings: Optional[AppSettings] = None):
    """Returns a client for `provider`. Every client has the same generate() and result shape."""
    try:
        return PROVIDERS[provider](settings=settings)
    except KeyError:
        raise ValueError(f"Unknown provider '{provider}'. Choose one of: {', '.join(PROVIDERS)}.") from None


__all__ = ["OllamaClient", "GroqClient", "OpenRouterClient", "RateLimitError", "PROVIDERS", "get_client"]
