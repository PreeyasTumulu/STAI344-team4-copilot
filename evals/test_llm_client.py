import sys
import os
from unittest.mock import patch, MagicMock

# Ensure imports work from repo root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.llm_client import OllamaClient, RateLimitError
from core.config import AppSettings


def test_standard_result_success():
    """Verify OllamaClient returns standard schema with real token counts."""
    client = OllamaClient()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "response": "Paris is the capital of France.",
        "prompt_eval_count": 14,
        "eval_count": 8,
        "total_duration": 450_000_000  # 450ms
    }

    with patch("requests.post", return_value=mock_resp):
        res = client.generate("What is the capital of France?")
        assert res["ok"] is True
        assert "Paris" in res["text"]
        assert res["error"] is None
        assert res["metrics"]["prompt_tokens"] == 14
        assert res["metrics"]["completion_tokens"] == 8
        assert res["metrics"]["latency_ms"] == 450.0


def test_missing_model_404():
    """Verify missing model returns structured error message."""
    client = OllamaClient(model_name="non_existent_model:latest")
    mock_resp = MagicMock()
    mock_resp.status_code = 404

    with patch("requests.post", return_value=mock_resp):
        res = client.generate("Test prompt")
        assert res["ok"] is False
        assert "not found in Ollama" in res["error"]


def test_rate_limiter_enforcement():
    """Verify sliding-window rate limit triggers when calls exceed limit."""
    custom_settings = AppSettings(RATE_LIMIT_PER_MINUTE=2)
    client = OllamaClient(settings=custom_settings)
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"response": "ok", "prompt_eval_count": 5, "eval_count": 2, "total_duration": 100_000_000}

    with patch("requests.post", return_value=mock_resp):
        res1 = client.generate("Call 1")
        assert res1["ok"] is True
        res2 = client.generate("Call 2")
        assert res2["ok"] is True
        # Third call should hit rate limit
        res3 = client.generate("Call 3")
        assert res3["ok"] is False
        assert "RateLimitError" in res3["error"]


if __name__ == "__main__":
    test_standard_result_success()
    print("test_standard_result_success passed!")
    test_missing_model_404()
    print("test_missing_model_404 passed!")
    test_rate_limiter_enforcement()
    print("test_rate_limiter_enforcement passed!")
