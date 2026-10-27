import time
import requests
from typing import Dict, Any, Optional

from core.config import get_settings, AppSettings


class RateLimitError(Exception):
    """Raised when sliding-window rate limit quota is exceeded."""
    pass


class OllamaClient:
    """Robust Ollama LLM provider client enforcing standard result schema, timeouts, and metrics."""

    def __init__(self, settings: Optional[AppSettings] = None, model_name: Optional[str] = None):
        self.settings = settings or get_settings()
        self.model = model_name or self.settings.ollama_model
        self.base_url = self.settings.ollama_base_url.rstrip("/")
        self.url = f"{self.base_url}/api/generate"
        self.timeout = self.settings.ollama_timeout_seconds
        self.rate_limit = self.settings.rate_limit_per_minute
        self.call_history = []

    def _check_rate_limit(self) -> None:
        """Sliding-window rate limiter checking calls within last 60 seconds."""
        current_time = time.time()
        self.call_history = [t for t in self.call_history if current_time - t < 60]
        if len(self.call_history) >= self.rate_limit:
            raise RateLimitError("RateLimitError: API quota exceeded (5 calls/min). Please wait before retrying.")
        self.call_history.append(current_time)

    def generate(self, prompt: str, system_prompt: str = "") -> Dict[str, Any]:
        """Generates response adhering to PRD §6.4 standard result contract."""
        try:
            self._check_rate_limit()
        except RateLimitError as e:
            return {
                "ok": False,
                "text": "",
                "error": str(e),
                "metrics": {
                    "latency_ms": 0.0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "model": self.model
                }
            }

        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False
        }

        start_time = time.time()
        try:
            response = requests.post(self.url, json=payload, timeout=self.timeout)
            duration_ms = (time.time() - start_time) * 1000

            if response.status_code == 404:
                return {
                    "ok": False,
                    "text": "",
                    "error": f"Model '{self.model}' not found in Ollama. Run: ollama pull {self.model}",
                    "metrics": {
                        "latency_ms": duration_ms,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "model": self.model
                    }
                }

            response.raise_for_status()
            data = response.json()

            # Prefer real token metrics from Ollama response, fallback to word heuristic
            prompt_tokens = data.get("prompt_eval_count")
            if prompt_tokens is None:
                prompt_tokens = int(len(prompt.split()) * 1.3)

            completion_tokens = data.get("eval_count")
            if completion_tokens is None:
                completion_tokens = int(len(data.get("response", "").split()) * 1.3)

            latency_ms = data.get("total_duration", 0) / 1_000_000
            if latency_ms <= 0:
                latency_ms = duration_ms

            return {
                "ok": True,
                "text": data.get("response", ""),
                "error": None,
                "metrics": {
                    "latency_ms": latency_ms,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "model": self.model
                }
            }

        except requests.exceptions.ConnectionError:
            return {
                "ok": False,
                "text": "",
                "error": "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`).",
                "metrics": {
                    "latency_ms": (time.time() - start_time) * 1000,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "model": self.model
                }
            }
        except requests.exceptions.Timeout:
            return {
                "ok": False,
                "text": "",
                "error": f"Request timed out after {self.timeout}s waiting for Ollama.",
                "metrics": {
                    "latency_ms": (time.time() - start_time) * 1000,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "model": self.model
                }
            }
        except Exception as e:
            return {
                "ok": False,
                "text": "",
                "error": f"Ollama generation failed: {str(e)}",
                "metrics": {
                    "latency_ms": (time.time() - start_time) * 1000,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "model": self.model
                }
            }
