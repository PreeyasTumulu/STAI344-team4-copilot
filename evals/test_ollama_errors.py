"""COP-13: Ollama failures must reach the user as a readable error, never as an empty answer.

The client-level cases (Ollama down, model not pulled, timeout) are covered in
evals/test_llm_client.py since COP-30/COP-42. This file covers what is left from the bug report:
  * an HTTP error other than 404 (e.g. 500) is caught,
  * the configured timeout is actually passed to requests,
  * the graph sets state["error"] for every failure, end to end with the real OllamaClient
    (the original bug: Ollama down gave error=None and final_response='').
"""
import os
import sys

import pytest
import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.config import AppSettings
from core.graph import CopilotGraph
from core.llm.client import OllamaClient


class FakeResponse:
    """Minimal stand-in for a streamed requests.Response."""

    def __init__(self, status_code, lines=None):
        self.status_code = status_code
        self._lines = lines or []
        self.text = f"HTTP {status_code}"

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} Server Error", response=self)

    def iter_lines(self):
        return iter(self._lines)


def fake_post(response=None, exc=None):
    def _post(url, json=None, stream=None, timeout=None, **kwargs):
        _post.timeout = timeout
        if exc:
            raise exc
        return response
    _post.timeout = None
    return _post


def make_client(**env):
    settings = AppSettings(**{"RATE_LIMIT_PER_MINUTE": 100, **env})
    return OllamaClient(settings=settings, model_name="qwen2.5:7b")


def test_server_error_is_caught(monkeypatch):
    monkeypatch.setattr(requests, "post", fake_post(FakeResponse(500)))
    result = make_client().generate("hi")
    assert result["ok"] is False
    assert "500" in result["error"]


def test_configured_timeout_is_passed_to_requests(monkeypatch):
    post = fake_post(exc=requests.exceptions.Timeout())
    monkeypatch.setattr(requests, "post", post)
    result = make_client(OLLAMA_TIMEOUT_SECONDS=5).generate("hi")
    assert post.timeout == 5
    assert result["ok"] is False
    assert "5.0s" in result["error"]


@pytest.mark.parametrize(
    "post, expected",
    [
        (fake_post(exc=requests.exceptions.ConnectionError()), "Failed to connect to local Ollama"),
        (fake_post(FakeResponse(404)), "ollama pull qwen2.5:7b"),
        (fake_post(exc=requests.exceptions.Timeout()), "timed out"),
        (fake_post(FakeResponse(500)), "500"),
    ],
    ids=["ollama-down", "model-not-pulled", "timeout", "server-error"],
)
def test_graph_sets_error_for_every_ollama_failure(monkeypatch, post, expected):
    """The original bug: with Ollama down the graph returned error=None and an empty answer."""
    monkeypatch.setattr(requests, "post", post)
    final_state = CopilotGraph(client=make_client()).run("hi")

    assert final_state["error"] is not None
    assert expected in final_state["error"]
    assert final_state["final_response"], "UI would show an empty success box"
    assert final_state["metrics"]["steps_taken"] == 1
    assert final_state["tool_calls"] == []
