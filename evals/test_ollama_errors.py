import sys
import os
import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from core.wrapper import CappedOllamaClient
from core.graph import CopilotGraph


class FakeResponse:
    """Minimal stand-in for requests.Response."""
    def __init__(self, status_code, data=None):
        self.status_code = status_code
        self._data = data or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} Error", response=self)

    def json(self):
        return self._data


def fake_post(response=None, exc=None):
    def _post(url, json=None, timeout=None):
        _post.timeout = timeout
        if exc:
            raise exc
        return response
    return _post


class ErrorClient:
    """Mock client that always returns the wrapper's error shape."""
    def generate(self, prompt, system_prompt=""):
        return {"error": "Failed to connect to local Ollama. Is it running?"}


def test_model_not_pulled_returns_readable_error(monkeypatch):
    monkeypatch.setattr(requests, "post", fake_post(FakeResponse(404)))
    result = CappedOllamaClient(model_name="llama3").generate("hi")
    assert "error" in result
    assert "ollama pull llama3" in result["error"]


def test_server_error_is_caught(monkeypatch):
    monkeypatch.setattr(requests, "post", fake_post(FakeResponse(500)))
    result = CappedOllamaClient().generate("hi")
    assert "error" in result


def test_timeout_is_set_and_caught(monkeypatch):
    post = fake_post(exc=requests.exceptions.Timeout())
    monkeypatch.setattr(requests, "post", post)
    result = CappedOllamaClient(timeout_seconds=5).generate("hi")
    assert post.timeout == 5
    assert "5 seconds" in result["error"]


def test_connection_error_is_caught(monkeypatch):
    monkeypatch.setattr(requests, "post", fake_post(exc=requests.exceptions.ConnectionError()))
    result = CappedOllamaClient().generate("hi")
    assert "Failed to connect" in result["error"]


def test_graph_sets_error_when_ollama_down():
    final_state = CopilotGraph(client=ErrorClient()).run("hi")
    assert final_state["error"] == "Failed to connect to local Ollama. Is it running?"
    assert final_state["final_response"]
    assert final_state["metrics"]["steps_taken"] == 1
