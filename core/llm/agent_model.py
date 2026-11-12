"""Pydantic AI model for the agent node (COP-34), built from our provider clients.

Ollama, Groq and OpenRouter all speak the OpenAI chat API, so one OpenAIChatModel covers them
(R3, docs/research/R3-pydantic-ai-langgraph.md). Settings (base URL, timeout, key, cloud on/off)
come from the same OllamaClient / GroqClient / OpenRouterClient the rest of the app uses, and
errors are turned into the same readable messages those clients return.
"""
import os
from typing import Any, Optional

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

import httpx
from openai import AsyncOpenAI
from pydantic_ai.exceptions import ModelConnectionError, ModelHTTPError, ModelTimeoutError
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.settings import ModelSettings
from pydantic_ai.providers.openai import OpenAIProvider

LABELS = {"ollama": "Ollama", "groq": "Groq", "openrouter": "OpenRouter"}


def build_agent_model(
    client: Any, http_client: Optional[httpx.AsyncClient] = None, first_token_timeout: Optional[float] = None
) -> OpenAIChatModel:
    """Returns the Pydantic AI model for `client`. Raises ValueError if the provider can't be used
    (cloud turned off, or no API key), with a message for the user.

    `first_token_timeout` caps the wait for the first streamed bytes (and any later silence), so a
    local model that is too slow fails fast and the graph can fall back to the cloud (COP-7)."""
    provider = getattr(client, "provider", "ollama")
    if provider == "ollama":
        base_url, api_key = f"{client.base_url}/v1", "ollama"
    else:
        label = LABELS.get(provider, provider)
        if not client.enabled:
            raise ValueError(
                f"Cloud models are off. Set CLOUD_ENABLED=true in .env (or cloud.enabled in "
                f"config/models.yaml) to use {label}."
            )
        api_key = client._api_key()
        if not api_key:
            raise ValueError(f"{client.key_env} is not set. Add it to .env to use {label}.")
        base_url = client.config.base_url
    timeout = httpx.Timeout(client.timeout, read=first_token_timeout or client.timeout)
    openai_client = AsyncOpenAI(
        base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0, http_client=http_client
    )
    settings = None
    backups = getattr(getattr(client, "config", None), "fallback_models", None)
    if provider == "openrouter" and backups:
        # OpenRouter tries these in order if the main model is down or rate-limited (R5).
        settings = ModelSettings(extra_body={"models": [client.model, *backups]})
    return OpenAIChatModel(client.model, provider=OpenAIProvider(openai_client=openai_client), settings=settings)


def describe_model_error(exc: Exception, client: Any) -> str:
    """Readable message for a failed model call, matching OllamaClient / the cloud clients."""
    provider = getattr(client, "provider", "ollama")
    label = LABELS.get(provider, provider)
    model = getattr(client, "model", "?")
    if isinstance(exc, ModelTimeoutError):
        return f"Request timed out after {getattr(client, 'timeout', '?')}s waiting for {label}."
    if isinstance(exc, ModelConnectionError):
        if provider == "ollama":
            return "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`)."
        return f"Could not reach {label}. Check your internet connection."
    if isinstance(exc, ModelHTTPError):
        status = exc.status_code
        if status == 404 and provider == "ollama":
            return f"Model '{model}' not found in Ollama. Run: ollama pull {model}"
        if status == 404:
            return f"{label} does not offer model '{model}' (HTTP 404). Check config/models.yaml."
        if status in (401, 403):
            return f"{label} rejected the API key (HTTP {status}). Check {getattr(client, 'key_env', 'the key')} in .env."
        if status in (402, 429):
            return f"{label} rate limit or quota reached (HTTP {status}). Wait a minute and try again."
        return f"{label} request failed (HTTP {status})."
    return f"{label} generation failed: {type(exc).__name__}: {str(exc)[:200]}"
