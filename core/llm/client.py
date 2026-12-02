import time
import json
from core.privacy import egress
from typing import Dict, Any, Optional, Generator, Tuple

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
        return make_result(False, provider=self.provider, model=self.model, error=message, latency_ms=round(latency_ms, 2), ttft_ms=0.0)

    def generate(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        """Generates response adhering to PRD §6.4 standard result contract with streamed TTFT."""
        try:
            self._check_rate_limit()
        except RateLimitError as e:
            return self._error(str(e))

        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": True
        }

        start_time = time.time()
        elapsed_ms = lambda: (time.time() - start_time) * 1000
        try:
            response = egress.request("ollama", "chat", "your prompt", url=self.url, json=payload, stream=True,
                                      timeout=self.timeout)
            duration_ms = elapsed_ms()

            if response.status_code == 404:
                return self._error(
                    f"Model '{self.model}' not found in Ollama. Run: ollama pull {self.model}", duration_ms
                )

            response.raise_for_status()

            ttft_ms: Optional[float] = None
            text_chunks = []
            final_metadata: Dict[str, Any] = {}
            has_stream_lines = False

            # Read streamed NDJSON lines to measure Time To First Token (TTFT)
            if hasattr(response, "iter_lines"):
                try:
                    for line in response.iter_lines():
                        if not line:
                            continue
                        has_stream_lines = True
                        if isinstance(line, bytes):
                            line = line.decode("utf-8")
                        chunk = json.loads(line)
                        token = chunk.get("response", "")
                        if token:
                            if ttft_ms is None:
                                ttft_ms = (time.time() - start_time) * 1000
                            text_chunks.append(token)
                        if chunk.get("done"):
                            final_metadata = chunk
                except Exception:
                    has_stream_lines = False

            # Fallback for non-streaming mocks or single JSON payloads
            if not has_stream_lines:
                data = response.json() if hasattr(response, "json") else {}
                text = data.get("response", "")
                final_metadata = data
                ttft_ns = data.get("load_duration", 0) + data.get("prompt_eval_duration", 0)
                ttft_ms = ttft_ns / 1_000_000 if ttft_ns else elapsed_ms()
            else:
                text = "".join(text_chunks)

            # Prefer real token metrics from Ollama response, fallback to word heuristic
            prompt_tokens = final_metadata.get("prompt_eval_count")
            if prompt_tokens is None:
                prompt_tokens = estimate_tokens(prompt)

            completion_tokens = final_metadata.get("eval_count")
            if completion_tokens is None:
                completion_tokens = estimate_tokens(text)

            latency_ms = final_metadata.get("total_duration", 0) / 1_000_000
            if latency_ms <= 0:
                latency_ms = duration_ms

            if ttft_ms is None or ttft_ms <= 0:
                ttft_ms = latency_ms

            return make_result(
                True,
                provider=self.provider,
                model=self.model,
                text=text,
                latency_ms=round(latency_ms, 2),
                ttft_ms=round(ttft_ms, 2) if ttft_ms is not None else None,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )

        except egress.exceptions.ConnectionError:
            return self._error(
                "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`).", elapsed_ms()
            )
        except egress.exceptions.Timeout:
            return self._error(f"Request timed out after {self.timeout}s waiting for Ollama.", elapsed_ms())
        except Exception as e:
            return self._error(f"Ollama generation failed: {str(e)}", elapsed_ms())

    def stream_tokens(self, prompt: str, system_prompt: str = "") -> Generator[Tuple[str, Optional[Dict[str, Any]]], None, None]:
        """Generator yielding tokens incrementally followed by final metrics."""
        self._check_rate_limit()
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": True
        }
        start_time = time.time()
        ttft_ms = None
        full_text = []

        response = egress.request("ollama", "chat", "your prompt", url=self.url, json=payload, stream=True,
                                  timeout=self.timeout)
        response.raise_for_status()

        final_meta = {}
        for line in response.iter_lines():
            if not line:
                continue
            if isinstance(line, bytes):
                line = line.decode("utf-8")
            chunk = json.loads(line)
            token = chunk.get("response", "")
            if token:
                if ttft_ms is None:
                    ttft_ms = (time.time() - start_time) * 1000
                full_text.append(token)
                yield token, None
            if chunk.get("done"):
                final_meta = chunk

        total_latency = (time.time() - start_time) * 1000
        metrics = {
            "latency_ms": round(total_latency, 2),
            "ttft_ms": round(ttft_ms if ttft_ms is not None else total_latency, 2),
            "prompt_tokens": final_meta.get("prompt_eval_count", estimate_tokens(prompt)),
            "completion_tokens": final_meta.get("eval_count", len(full_text)),
            "model": self.model,
            "provider": self.provider
        }
        yield "", metrics

    def check_health(self) -> Dict[str, Any]:
        """Live health check against Ollama daemon and configured model.
        Returns status ('ONLINE', 'DEGRADED', 'OFFLINE'), latency_ms,
        model_available (bool), and list of available models.
        """
        start_time = time.time()
        try:
            resp = egress.request("ollama", "health check", "nothing", method="GET",
                                  url=f"{self.base_url}/api/tags", timeout=3.0)
            latency_ms = (time.time() - start_time) * 1000
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", [])]
                # Exact tag match: `llama3` must not count as pulled just because `llama3.2:3b` is (COP-45).
                model_available = _tag(self.model) in {_tag(m) for m in models}
                status = "ONLINE" if model_available else "DEGRADED"
                return {
                    "status": status,
                    "latency_ms": round(latency_ms, 2),
                    "model": self.model,
                    "model_available": model_available,
                    "available_models": models,
                    "error": None if model_available else (
                        f"Model '{self.model}' not found in local Ollama library. "
                        f"Run: ollama pull {self.model}. Available: {models}"
                    )
                }
            else:
                return {
                    "status": "OFFLINE",
                    "latency_ms": round(latency_ms, 2),
                    "model": self.model,
                    "model_available": False,
                    "available_models": [],
                    "error": f"Ollama HTTP {resp.status_code}: {resp.text}"
                }
        except egress.exceptions.ConnectionError:
            return {
                "status": "OFFLINE",
                "latency_ms": round((time.time() - start_time) * 1000, 2),
                "model": self.model,
                "model_available": False,
                "available_models": [],
                "error": "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`)."
            }
        except egress.exceptions.Timeout:
            return {
                "status": "OFFLINE",
                "latency_ms": round((time.time() - start_time) * 1000, 2),
                "model": self.model,
                "model_available": False,
                "available_models": [],
                "error": "Health check timed out waiting for Ollama daemon."
            }
        except Exception as e:
            return {
                "status": "OFFLINE",
                "latency_ms": round((time.time() - start_time) * 1000, 2),
                "model": self.model,
                "model_available": False,
                "available_models": [],
                "error": str(e)
            }


def _tag(name: str) -> str:
    """Ollama treats `name` and `name:latest` as the same model."""
    return name if ":" in name else f"{name}:latest"
