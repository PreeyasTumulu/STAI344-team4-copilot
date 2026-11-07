import time
import json
import requests
from typing import Dict, Any, Optional, Generator, Tuple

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
        """Generates response adhering to PRD §6.4 standard result contract with streamed TTFT."""
        try:
            self._check_rate_limit()
        except RateLimitError as e:
            return {
                "ok": False,
                "text": "",
                "error": str(e),
                "metrics": {
                    "latency_ms": 0.0,
                    "ttft_ms": 0.0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "model": self.model
                }
            }

        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system_prompt,
            "stream": True
        }

        start_time = time.time()
        try:
            response = requests.post(self.url, json=payload, stream=True, timeout=self.timeout)
            duration_ms = (time.time() - start_time) * 1000

            if response.status_code == 404:
                return {
                    "ok": False,
                    "text": "",
                    "error": f"Model '{self.model}' not found in Ollama. Run: ollama pull {self.model}",
                    "metrics": {
                        "latency_ms": round(duration_ms, 2),
                        "ttft_ms": 0.0,
                        "prompt_tokens": 0,
                        "completion_tokens": 0,
                        "model": self.model
                    }
                }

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
                ttft_ms = (time.time() - start_time) * 1000
            else:
                text = "".join(text_chunks)

            # Prefer real token metrics from Ollama response, fallback to word heuristic
            prompt_tokens = final_metadata.get("prompt_eval_count")
            if prompt_tokens is None:
                prompt_tokens = int(len(prompt.split()) * 1.3)

            completion_tokens = final_metadata.get("eval_count")
            if completion_tokens is None:
                completion_tokens = int(len(text.split()) * 1.3)

            latency_ms = final_metadata.get("total_duration", 0) / 1_000_000
            if latency_ms <= 0:
                latency_ms = (time.time() - start_time) * 1000

            if ttft_ms is None or ttft_ms <= 0:
                ttft_ms = latency_ms

            return {
                "ok": True,
                "text": text,
                "error": None,
                "metrics": {
                    "latency_ms": round(latency_ms, 2),
                    "ttft_ms": round(ttft_ms, 2),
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
                    "latency_ms": round((time.time() - start_time) * 1000, 2),
                    "ttft_ms": 0.0,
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
                    "latency_ms": round((time.time() - start_time) * 1000, 2),
                    "ttft_ms": 0.0,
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
                    "latency_ms": round((time.time() - start_time) * 1000, 2),
                    "ttft_ms": 0.0,
                    "prompt_tokens": 0,
                    "completion_tokens": 0,
                    "model": self.model
                }
            }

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

        response = requests.post(self.url, json=payload, stream=True, timeout=self.timeout)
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
            "prompt_tokens": final_meta.get("prompt_eval_count", int(len(prompt.split()) * 1.3)),
            "completion_tokens": final_meta.get("eval_count", int(len(full_text))),
            "model": self.model
        }
        yield "", metrics

    def check_health(self) -> Dict[str, Any]:
        """Live health check against Ollama daemon and configured model.
        Returns status ('ONLINE', 'DEGRADED', 'OFFLINE'), latency_ms,
        model_available (bool), and list of available models.
        """
        start_time = time.time()
        try:
            resp = requests.get(f"{self.base_url}/api/tags", timeout=3.0)
            latency_ms = (time.time() - start_time) * 1000
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", [])]
                model_base = self.model.split(":")[0]
                model_available = any(self.model in m or m.startswith(model_base) for m in models)
                status = "ONLINE" if model_available else "DEGRADED"
                return {
                    "status": status,
                    "latency_ms": round(latency_ms, 2),
                    "model": self.model,
                    "model_available": model_available,
                    "available_models": models,
                    "error": None if model_available else f"Model '{self.model}' not found in local Ollama library. Available: {models}"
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
        except requests.exceptions.ConnectionError:
            return {
                "status": "OFFLINE",
                "latency_ms": round((time.time() - start_time) * 1000, 2),
                "model": self.model,
                "model_available": False,
                "available_models": [],
                "error": "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`)."
            }
        except requests.exceptions.Timeout:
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
