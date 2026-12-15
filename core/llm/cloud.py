"""Groq and OpenRouter providers (F6-01, COP-38).

Both speak the OpenAI chat-completions API, so one streaming client serves both. Streaming
is what gives a real time to first token. Each client returns the same standard result as
OllamaClient (see core/llm/base.py), with `metrics.model` set to the model that actually
answered, which matters on OpenRouter when it falls back to a backup model.

Cloud is off by default (see core.config.cloud_enabled). API keys come from .env through
AppSettings and are never logged, printed or put in an error message.

Every call goes through the egress gate (COP-61): without the user's OK for this provider
("Allow once" or "Always"), generate() returns a consent error and sends nothing.

Personal data is redacted before it is sent and restored in the answer (COP-96,
core/privacy/redact.py). A prompt that names a minor is not sent at all.
"""
import json
import time
from typing import Any, Dict, List, Optional

from core.config import AppSettings, CloudProviderConfig, cloud_enabled, get_settings, load_cloud_config
from core.llm.base import RateLimitError, SlidingWindowLimiter, estimate_tokens, make_result
from core.privacy import egress, redact

CONNECT_TIMEOUT_SECONDS = 10


class _FirstTokenTimeout(Exception):
    pass


class OpenAICompatibleClient:
    """Streaming chat-completions client. Subclasses set the provider name, label and key."""

    provider = ""
    label = ""
    key_env = ""

    def __init__(
        self,
        settings: Optional[AppSettings] = None,
        model_name: Optional[str] = None,
        config: Optional[CloudProviderConfig] = None,
        enabled: Optional[bool] = None,
    ):
        self.settings = settings or get_settings()
        cloud = load_cloud_config()
        self.config = config or cloud.providers[self.provider]
        self.enabled = cloud_enabled(self.settings, cloud) if enabled is None else enabled
        self.model = model_name or self.config.model
        self.url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        self.first_token_timeout = self.config.first_token_timeout_seconds
        self.timeout = self.config.timeout_seconds
        self._limiter = SlidingWindowLimiter(self.settings.rate_limit_per_minute)

    def __repr__(self) -> str:
        # Never include the key.
        return f"{type(self).__name__}(model={self.model!r}, enabled={self.enabled})"

    def _api_key(self) -> str:
        secret = getattr(self.settings, f"{self.provider}_api_key", None)
        return secret.get_secret_value().strip() if secret else ""

    def _payload(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        return {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "stream_options": {"include_usage": True},
            "max_tokens": self.config.max_tokens,
        }

    def _error(self, message: str, latency_ms: float = 0.0, model: Optional[str] = None) -> Dict[str, Any]:
        return make_result(
            False, provider=self.provider, model=model or self.model, error=message, latency_ms=latency_ms
        )

    def _http_error(self, response: egress.Response) -> str:
        status = response.status_code
        detail = _error_detail(response)
        if status in (401, 403):
            return f"{self.label} rejected the API key (HTTP {status}). Check {self.key_env} in .env."
        if status in (402, 429):
            retry = response.headers.get("Retry-After")
            wait = f" Retry after {retry} s." if retry else " Wait a minute and try again."
            return f"{self.label} rate limit or quota reached (HTTP {status}).{wait}{detail}"
        if status == 404:
            return f"{self.label} does not offer model '{self.model}' (HTTP 404). Check config/models.yaml.{detail}"
        return f"{self.label} request failed (HTTP {status}).{detail}"

    def _timeout_error(self, first_token: Optional[float], elapsed_ms: float) -> Dict[str, Any]:
        if first_token is None:
            message = (
                f"{self.label} sent no answer within {self.first_token_timeout:g} s (first-token timeout). "
                "The free model may be busy; try again or switch provider."
            )
        else:
            message = f"{self.label} stopped responding mid-answer (timeout {self.timeout:g} s)."
        return self._error(message, elapsed_ms)

    def generate(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        """Same contract as OllamaClient.generate: never raises, always the standard result."""
        if not self.enabled:
            return self._error(
                f"Cloud models are off. Set CLOUD_ENABLED=true in .env (or cloud.enabled in "
                f"config/models.yaml) to use {self.label}."
            )
        api_key = self._api_key()
        if not api_key:
            return self._error(f"{self.key_env} is not set. Add it to .env to use {self.label}.")
        try:
            self._limiter.check()
        except RateLimitError as e:
            return self._error(str(e))

        redactor = redact.current() or redact.Redactor(redact.people())
        if redactor.mentions_minor(prompt) or redactor.mentions_minor(system_prompt):
            return self._error(str(redact.MinorDataBlocked(self.provider)))
        messages = ([{"role": "system", "content": redactor.redact(system_prompt)}] if system_prompt else [])
        messages.append({"role": "user", "content": redactor.redact(prompt)})

        start = time.perf_counter()
        elapsed_ms = lambda: (time.perf_counter() - start) * 1000
        first_token: Optional[float] = None
        response = None
        try:
            response = egress.request(
                self.provider,
                "chat",
                f"your prompt ({len(prompt) + len(system_prompt)} characters)",
                url=self.url,
                json=self._payload(messages),
                headers={"Authorization": f"Bearer {api_key}"},
                stream=True,
                # The read timeout also covers silence before the first byte.
                timeout=(CONNECT_TIMEOUT_SECONDS, self.first_token_timeout),
            )
            if response.status_code != 200:
                return self._error(self._http_error(response), elapsed_ms())

            parts: List[str] = []
            served_by: Optional[str] = None
            usage: Dict[str, Any] = {}
            for line in response.iter_lines():
                waited = time.perf_counter() - start
                # Keep-alive comments (": OPENROUTER PROCESSING") also land here, so a model
                # that only sends keep-alives still hits the first-token timeout.
                if (first_token is None and waited > self.first_token_timeout) or waited > self.timeout:
                    raise _FirstTokenTimeout()
                if not line.startswith(b"data: ") or line == b"data: [DONE]":
                    continue
                try:
                    chunk = json.loads(line[6:])
                except json.JSONDecodeError:
                    continue
                if chunk.get("error"):
                    return self._error(self._stream_error(chunk["error"]), elapsed_ms(), served_by)
                served_by = chunk.get("model") or served_by
                usage = chunk.get("usage") or (chunk.get("x_groq") or {}).get("usage") or usage
                for choice in chunk.get("choices") or []:
                    content = (choice.get("delta") or {}).get("content")
                    if content:
                        if first_token is None:
                            first_token = time.perf_counter() - start
                        parts.append(content)

            text = redactor.restore("".join(parts))
            if not text:
                return self._error(
                    f"{self.label} returned an empty answer. The model may have spent its "
                    f"{self.config.max_tokens}-token limit on reasoning.",
                    elapsed_ms(),
                    served_by,
                )
            return make_result(
                True,
                provider=self.provider,
                model=served_by or self.model,
                text=text,
                latency_ms=elapsed_ms(),
                ttft_ms=first_token * 1000,
                prompt_tokens=usage.get("prompt_tokens") or estimate_tokens(prompt + " " + system_prompt),
                completion_tokens=usage.get("completion_tokens") or estimate_tokens(text),
            )

        except egress.EgressError as e:
            return self._error(str(e), elapsed_ms())
        except (_FirstTokenTimeout, egress.exceptions.Timeout):
            return self._timeout_error(first_token, elapsed_ms())
        except egress.exceptions.ConnectionError as e:
            # requests reports a read timeout during streaming as a ConnectionError.
            if "timed out" in str(e).lower():
                return self._timeout_error(first_token, elapsed_ms())
            return self._error(f"Could not reach {self.label}. Check your internet connection.", elapsed_ms())
        except Exception as e:
            return self._error(f"{self.label} generation failed: {type(e).__name__}", elapsed_ms())
        finally:
            if response is not None:
                response.close()

    def _stream_error(self, error: Any) -> str:
        """Errors sent inside the stream (OpenRouter does this after a 200)."""
        if not isinstance(error, dict):
            return f"{self.label} stream error."
        code = error.get("code")
        message = str(error.get("message") or "")[:200]
        if code in (429, "429", "rate_limit_exceeded"):
            return f"{self.label} rate limit or quota reached. Wait a minute and try again. ({message})"
        return f"{self.label} stream error ({code}): {message}"


class GroqClient(OpenAICompatibleClient):
    provider = "groq"
    label = "Groq"
    key_env = "GROQ_API_KEY"


class OpenRouterClient(OpenAICompatibleClient):
    provider = "openrouter"
    label = "OpenRouter"
    key_env = "OPENROUTER_API_KEY"

    def _payload(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        payload = super()._payload(messages)
        if self.config.fallback_models:
            # OpenRouter tries these in order if the main model is down or rate-limited.
            payload["models"] = [self.model, *self.config.fallback_models]
        return payload


def _error_detail(response: egress.Response) -> str:
    """Short provider message from an error body, if there is one."""
    try:
        error = response.json().get("error")
    except Exception:
        return ""
    message = error.get("message") if isinstance(error, dict) else error
    return f" {str(message)[:200]}" if message else ""
