import time
import requests
from typing import Dict, Any, Optional

from core.config import get_settings, AppSettings
from core.llm.base import RateLimitError, SlidingWindowLimiter, estimate_tokens, make_result


class OllamaClient:
    """Robust Ollama LLM provider client enforcing standard result schema, timeouts, and metrics."""

    provider = "ollama"

    def __init__(self, settings: Optional[AppSettings] = None, model_name: Optional[str] = None):
        self.settings = settings or get_settings()
        self.model = model_name or self.settings.ollama_model
        self.base_url = self.settings.ollama_base_url.rstrip("/")
        self.url = f"{self.base_url}/api/generate"
        self.timeout = self.settings.ollama_timeout_seconds
        self.rate_limit = self.settings.rate_limit_per_minute
        self._limiter = SlidingWindowLimiter(self.rate_limit)

    @property
    def call_history(self):
        return self._limiter.call_history

    def _check_rate_limit(self) -> None:
        """Sliding-window rate limiter checking calls within last 60 seconds."""
        self._limiter.check()

    def _error(self, message: str, latency_ms: float = 0.0) -> Dict[str, Any]:
        return make_result(False, provider=self.provider, model=self.model, error=message, latency_ms=latency_ms)

    def generate(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        """Generates response adhering to PRD §6.4 standard result contract."""
        try:
            self._check_rate_limit()
        except RateLimitError as e:
            return self._error(str(e))

        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False
        }

        start_time = time.time()
        elapsed_ms = lambda: (time.time() - start_time) * 1000
        try:
            response = requests.post(self.url, json=payload, timeout=self.timeout)
            duration_ms = elapsed_ms()

            if response.status_code == 404:
                return self._error(
                    f"Model '{self.model}' not found in Ollama. Run: ollama pull {self.model}", duration_ms
                )

            response.raise_for_status()
            data = response.json()
            text = data.get("response", "")

            # Prefer real token metrics from Ollama response, fallback to word heuristic
            prompt_tokens = data.get("prompt_eval_count")
            if prompt_tokens is None:
                prompt_tokens = estimate_tokens(prompt)

            completion_tokens = data.get("eval_count")
            if completion_tokens is None:
                completion_tokens = estimate_tokens(text)

            latency_ms = data.get("total_duration", 0) / 1_000_000
            if latency_ms <= 0:
                latency_ms = duration_ms

            # Without streaming, the first token arrives after loading and reading the prompt.
            ttft_ns = data.get("load_duration", 0) + data.get("prompt_eval_duration", 0)
            ttft_ms = ttft_ns / 1_000_000 if ttft_ns else None

            return make_result(
                True,
                provider=self.provider,
                model=self.model,
                text=text,
                latency_ms=latency_ms,
                ttft_ms=ttft_ms,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )

        except requests.exceptions.ConnectionError:
            return self._error(
                "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`).", elapsed_ms()
            )
        except requests.exceptions.Timeout:
            return self._error(f"Request timed out after {self.timeout}s waiting for Ollama.", elapsed_ms())
        except Exception as e:
            return self._error(f"Ollama generation failed: {str(e)}", elapsed_ms())
