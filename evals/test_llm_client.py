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


def test_ttft_measurement_streaming():
    """Verify Time to First Token (TTFT) is measured from streamed NDJSON chunks."""
    client = OllamaClient(model_name="qwen2.5:7b")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.iter_lines.return_value = [
        b'{"model":"qwen2.5:7b","response":"Hello","done":false}',
        b'{"model":"qwen2.5:7b","response":" world!","done":false}',
        b'{"model":"qwen2.5:7b","response":"","done":true,"total_duration":200000000,"prompt_eval_count":10,"eval_count":2}'
    ]

    with patch("requests.post", return_value=mock_resp):
        res = client.generate("Say hello")
        assert res["ok"] is True
        assert res["text"] == "Hello world!"
        assert res["metrics"]["prompt_tokens"] == 10
        assert res["metrics"]["completion_tokens"] == 2
        assert res["metrics"]["latency_ms"] == 200.0
        assert "ttft_ms" in res["metrics"]
        assert res["metrics"]["ttft_ms"] >= 0.0


def test_stream_tokens_generator():
    """Verify stream_tokens yields token chunks and final telemetry dictionary."""
    client = OllamaClient(model_name="qwen2.5:7b")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.iter_lines.return_value = [
        b'{"response":"AI","done":false}',
        b'{"response":" Copilot","done":false}',
        b'{"response":"","done":true,"total_duration":150000000,"prompt_eval_count":5,"eval_count":2}'
    ]

    with patch("requests.post", return_value=mock_resp):
        tokens = []
        metrics = None
        for tok, meta in client.stream_tokens("Hello"):
            if tok:
                tokens.append(tok)
            if meta:
                metrics = meta

        assert "".join(tokens) == "AI Copilot"
        assert metrics is not None
        assert metrics["prompt_tokens"] == 5
        assert metrics["completion_tokens"] == 2
        assert "ttft_ms" in metrics


def test_ollama_down_connection_error():
    """Verify Ollama down raises clear error message and zero TTFT."""
    import requests
    client = OllamaClient()

    with patch("requests.post", side_effect=requests.exceptions.ConnectionError("Connection refused")):
        res = client.generate("Test prompt")
        assert res["ok"] is False
        assert "Failed to connect to local Ollama" in res["error"]
        assert res["metrics"]["ttft_ms"] == 0.0
        assert res["metrics"]["prompt_tokens"] == 0


def test_ollama_timeout():
    """Verify timeout waiting for Ollama returns structured timeout error."""
    import requests
    client = OllamaClient()

    with patch("requests.post", side_effect=requests.exceptions.Timeout("Request timed out")):
        res = client.generate("Test prompt")
        assert res["ok"] is False
        assert "timed out" in res["error"]
        assert res["metrics"]["ttft_ms"] == 0.0


def test_health_check_online():
    """Verify real health check detects ONLINE status when model is present."""
    client = OllamaClient(model_name="qwen2.5:7b")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "models": [{"name": "qwen2.5:7b"}, {"name": "nomic-embed-text:latest"}]
    }

    with patch("requests.get", return_value=mock_resp):
        health = client.check_health()
        assert health["status"] == "ONLINE"
        assert health["model_available"] is True
        assert health["error"] is None
        assert "qwen2.5:7b" in health["available_models"]


def test_health_check_degraded_model_missing():
    """Verify real health check detects DEGRADED status when model is not pulled."""
    client = OllamaClient(model_name="mistral:latest")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "models": [{"name": "qwen2.5:7b"}]
    }

    with patch("requests.get", return_value=mock_resp):
        health = client.check_health()
        assert health["status"] == "DEGRADED"
        assert health["model_available"] is False
        assert "not found in local Ollama library" in health["error"]


def test_health_check_needs_exact_tag():
    """COP-45: `llama3` is not available just because `llama3.2:3b` is pulled."""
    client = OllamaClient(model_name="llama3")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"models": [{"name": "llama3.2:3b"}, {"name": "qwen2.5:7b"}]}

    with patch("requests.get", return_value=mock_resp):
        health = client.check_health()
        assert health["status"] == "DEGRADED"
        assert "ollama pull llama3" in health["error"]


def test_health_check_untagged_name_matches_latest():
    client = OllamaClient(model_name="nomic-embed-text")
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"models": [{"name": "nomic-embed-text:latest"}]}

    with patch("requests.get", return_value=mock_resp):
        assert client.check_health()["status"] == "ONLINE"


def test_health_check_offline():
    """Verify real health check detects OFFLINE status when daemon is down."""
    import requests
    client = OllamaClient()

    with patch("requests.get", side_effect=requests.exceptions.ConnectionError("Connection refused")):
        health = client.check_health()
        assert health["status"] == "OFFLINE"
        assert health["model_available"] is False
        assert "Ensure daemon is running" in health["error"]


def test_tool_registry_health_uses_real_client():
    """Verify ToolRegistry.get_system_health executes real client health check."""
    from core.tools.registry import ToolRegistry
    mock_client = MagicMock()
    mock_client.check_health.return_value = {
        "status": "ONLINE",
        "model_available": True,
        "latency_ms": 15.2,
        "error": None
    }
    raw = ToolRegistry.execute("get_system_health", client=mock_client)
    assert '"ollama_status": "ONLINE"' in raw
    assert '"model_available": true' in raw


if __name__ == "__main__":
    test_standard_result_success()
    print("test_standard_result_success passed!")
    test_missing_model_404()
    print("test_missing_model_404 passed!")
    test_rate_limiter_enforcement()
    print("test_rate_limiter_enforcement passed!")
    test_ttft_measurement_streaming()
    print("test_ttft_measurement_streaming passed!")
    test_stream_tokens_generator()
    print("test_stream_tokens_generator passed!")
    test_ollama_down_connection_error()
    print("test_ollama_down_connection_error passed!")
    test_ollama_timeout()
    print("test_ollama_timeout passed!")
    test_health_check_online()
    print("test_health_check_online passed!")
    test_health_check_degraded_model_missing()
    print("test_health_check_degraded_model_missing passed!")
    test_health_check_offline()
    print("test_health_check_offline passed!")
    test_tool_registry_health_uses_real_client()
    print("test_tool_registry_health_uses_real_client passed!")
