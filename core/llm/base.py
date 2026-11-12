"""Pieces shared by every provider: the standard result (PRD 6.4) and the rate limiter."""
import time
from typing import Any, Dict, List, Optional


class RateLimitError(Exception):
    """Raised when sliding-window rate limit quota is exceeded."""
    pass


class SlidingWindowLimiter:
    """Allows `limit` calls in any 60 second window."""

    def __init__(self, limit: int):
        self.limit = limit
        self.call_history: List[float] = []

    def check(self) -> None:
        current_time = time.time()
        self.call_history = [t for t in self.call_history if current_time - t < 60]
        if len(self.call_history) >= self.limit:
            raise RateLimitError(
                f"RateLimitError: API quota exceeded ({self.limit} calls/min). Please wait before retrying."
            )
        self.call_history.append(current_time)


def make_result(
    ok: bool,
    *,
    provider: str,
    model: str,
    text: str = "",
    error: Optional[str] = None,
    latency_ms: float = 0.0,
    ttft_ms: Optional[float] = None,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
) -> Dict[str, Any]:
    """The one result shape every provider returns, so callers never branch on provider."""
    return {
        "ok": ok,
        "text": text,
        "error": error,
        "metrics": {
            "latency_ms": latency_ms,
            "ttft_ms": ttft_ms,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "model": model,
            "provider": provider,
        },
    }


def estimate_tokens(text: str) -> int:
    """Word-count heuristic, used only when a provider sends no token counts."""
    return int(len(text.split()) * 1.3)
