"""Pydantic AI model for the agent node (COP-34), built from our provider clients.

Ollama, Groq and OpenRouter all speak the OpenAI chat API, so one OpenAIChatModel covers them
(R3, docs/research/R3-pydantic-ai-langgraph.md). Settings (base URL, timeout, key, cloud on/off)
come from the same OllamaClient / GroqClient / OpenRouterClient the rest of the app uses, and
errors are turned into the same readable messages those clients return.

Every request the OpenAI SDK makes goes through the egress gate (COP-61): the httpx client gets
the gate's event hooks, which check consent and write the audit log. The graph asks the user
before it uses a cloud model, so the hook normally only confirms that choice.

Cloud models are wrapped in `RedactingModel` (COP-96): names, phone numbers, emails and bank/UPI
numbers in the messages are swapped for placeholders before the request is built, and a request
that names a minor is stopped. The graph puts the real values back in the answer.
"""
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Optional

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from openai import AsyncOpenAI, DefaultAsyncHttpxClient, Timeout
from pydantic_ai.exceptions import ModelConnectionError, ModelHTTPError, ModelTimeoutError
from pydantic_ai.messages import ModelMessagesTypeAdapter
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.settings import ModelSettings
from pydantic_ai.providers.openai import OpenAIProvider

from core.privacy import egress, redact

LABELS = {"ollama": "Ollama", "groq": "Groq", "openrouter": "OpenRouter"}


def build_agent_model(
    client: Any, http_client: Optional[Any] = None, first_token_timeout: Optional[float] = None
) -> OpenAIChatModel:
    """Returns the Pydantic AI model for `client`. Raises ValueError if the provider can't be used
    (cloud turned off, or no API key), with a message for the user.

    `first_token_timeout` caps the wait for the first streamed bytes (and any later silence), so a
    local model that is too slow fails fast and the graph can fall back to the cloud (COP-7).

    `http_client` is for tests (a mock transport); by default the client goes through the gate."""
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
    timeout = Timeout(client.timeout, read=first_token_timeout or client.timeout)
    if http_client is None:
        http_client = DefaultAsyncHttpxClient(event_hooks=egress.httpx_event_hooks(provider, "chat"))
    openai_client = AsyncOpenAI(
        base_url=base_url, api_key=api_key, timeout=timeout, max_retries=0, http_client=http_client
    )
    settings = None
    backups = getattr(getattr(client, "config", None), "fallback_models", None)
    if provider == "openrouter" and backups:
        # OpenRouter tries these in order if the main model is down or rate-limited (R5).
        settings = ModelSettings(extra_body={"models": [client.model, *backups]})
    # Ollama ignores `max_completion_tokens`, the newer name pydantic-ai uses, so without this the
    # length cap (COP-111) is never applied and a looping answer runs on. It obeys `max_tokens`, as does
    # OpenRouter. Groq documents the newer name.
    profile = OpenAIModelProfile(openai_chat_supports_max_completion_tokens=False) if provider != "groq" else None
    return OpenAIChatModel(client.model, provider=OpenAIProvider(openai_client=openai_client), settings=settings,
                           profile=profile)


class RedactingModel(WrapperModel):
    """A cloud model that only ever sees redacted messages (COP-96, DPDP s4/s16).

    Uses the run's redactor (`redact.using`, set by the graph) so placeholders stay the same
    across steps; without one, a fresh redactor with the workspace's names. Responses come back
    with placeholders: the graph restores them, because the streamed parts are assembled by
    pydantic-ai after this wrapper."""

    def __init__(self, wrapped: Any, destination: str):
        super().__init__(wrapped)
        self.destination = destination

    def _redacted(self, messages: list) -> list:
        redactor = redact.current() or redact.Redactor(redact.people())
        dumped = ModelMessagesTypeAdapter.dump_python(messages, mode="json")
        redactor.check_minors(dumped, self.destination)  # raises MinorDataBlocked: nothing is sent
        return ModelMessagesTypeAdapter.validate_python(redactor.redact_obj(dumped))

    async def request(self, messages, model_settings, model_request_parameters):
        return await self.wrapped.request(self._redacted(messages), model_settings, model_request_parameters)

    @asynccontextmanager
    async def request_stream(self, messages, model_settings, model_request_parameters,
                             run_context=None) -> AsyncIterator[Any]:
        async with self.wrapped.request_stream(
            self._redacted(messages), model_settings, model_request_parameters, run_context
        ) as response_stream:
            yield response_stream


def describe_model_error(exc: Exception, client: Any) -> str:
    """Readable message for a failed model call, matching OllamaClient / the cloud clients."""
    if isinstance(exc, egress.EgressError):  # e.g. MinorDataBlocked: already a message for the user
        return str(exc)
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
