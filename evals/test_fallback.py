"""Fallback from the local model to cloud models (F6-02, COP-7). Mocked providers only.

Consent for the cloud providers is given up front here (fixture below); the privacy prompt the
fallback raises without it is tested in test_egress.py (COP-61).

Order from R5: local qwen2.5:7b -> Groq openai/gpt-oss-20b -> OpenRouter. Only when cloud is on.
Triggers: any model error (Ollama down, model not pulled, HTTP error) or no first token within
the local first-token budget. Every cloud answer carries the R5 cloud notice; local answers don't.
"""
import json
import logging
import os
import sys

import httpx
import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from core.config import AppSettings, load_cloud_config
from core.graph import CopilotGraph
from core.graph.graph import default_fallbacks
from core.llm import GroqClient, OllamaClient, OpenRouterClient
from core.llm.agent_model import build_agent_model


@pytest.fixture(autouse=True)
def no_real_cloud_env(monkeypatch):
    """core.config runs load_dotenv() on import, so a developer's real keys in .env end up in
    os.environ and override what each test sets. Clear them so every test only sees its own."""
    for name in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "CLOUD_ENABLED"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def cloud_consent(egress_gate):
    """These tests are about the fallback order, so the user has already picked "Always" for both
    providers. Since COP-61 the graph asks first otherwise: see test_egress.py."""
    egress_gate.record("groq", "always")
    egress_gate.record("openrouter", "always")


def settings(**env):
    return AppSettings(_env_file=None, **{"RATE_LIMIT_PER_MINUTE": 100, **env})


def ollama(handler):
    client = OllamaClient(settings=settings(), model_name="qwen2.5:7b")
    return client, build_agent_model(client, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def raise_(exc):
    def handler(request):
        raise exc
    return handler


def status(code):
    return lambda request: httpx.Response(code, json={"error": {"message": f"HTTP {code}"}})


def text_model(text, calls=None):
    async def stream(messages, info):
        if calls is not None:
            calls.append(messages)
        yield text
    return FunctionModel(stream_function=stream, model_name="scripted")


def tool_then_text(text, calls):
    async def stream(messages, info):
        calls.append(messages)
        if any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield text
        else:
            yield {0: DeltaToolCall(name="get_system_health", json_args="{}", tool_call_id="c1")}
    return FunctionModel(stream_function=stream, model_name="scripted")


def groq(model):
    return GroqClient(settings=settings(GROQ_API_KEY="test-key"), enabled=True), model


def openrouter(model):
    return OpenRouterClient(settings=settings(OPENROUTER_API_KEY="test-key"), enabled=True), model


# ---------------------------------------------------------------- when it falls back


@pytest.mark.parametrize("handler, reason", [
    (raise_(httpx.ConnectError("refused")), "Failed to connect to local Ollama"),
    (status(404), "ollama pull qwen2.5:7b"),
    (status(500), "HTTP 500"),
    (raise_(httpx.ReadTimeout("no first token")), "timed out"),
], ids=["ollama-down", "model-not-pulled", "server-error", "first-token-too-slow"])
def test_local_failure_falls_back_to_groq(handler, reason):
    client, model = ollama(handler)
    graph = CopilotGraph(client=client, model=model, fallbacks=[groq(text_model("Answer from Groq."))])
    state = graph.run("hi")

    assert state["error"] is None
    assert state["final_response"].strip() == "Answer from Groq."
    assert state["metrics"]["provider"] == "groq"
    assert state["metrics"]["model"] == "openai/gpt-oss-20b"
    assert len(state["metrics"]["fallbacks"]) == 1
    assert state["metrics"]["fallbacks"][0]["from"] == "ollama/qwen2.5:7b"
    assert reason in state["metrics"]["fallbacks"][0]["reason"]


def test_groq_failure_falls_back_to_openrouter():
    client, model = ollama(raise_(httpx.ConnectError("refused")))
    groq_client, _ = groq(None)
    groq_model = build_agent_model(groq_client, http_client=httpx.AsyncClient(transport=httpx.MockTransport(status(429))))
    graph = CopilotGraph(client=client, model=model, fallbacks=[
        (groq_client, groq_model), openrouter(text_model("Answer from OpenRouter.")),
    ])
    state = graph.run("hi")

    assert state["final_response"].strip() == "Answer from OpenRouter."
    assert state["metrics"]["provider"] == "openrouter"
    assert [f["from"] for f in state["metrics"]["fallbacks"]] == ["ollama/qwen2.5:7b", "groq/openai/gpt-oss-20b"]
    assert "rate limit" in state["metrics"]["fallbacks"][1]["reason"]


def test_every_model_failing_reports_all_errors():
    client, model = ollama(raise_(httpx.ConnectError("refused")))
    groq_client, _ = groq(None)
    groq_model = build_agent_model(groq_client, http_client=httpx.AsyncClient(transport=httpx.MockTransport(status(401))))
    state = CopilotGraph(client=client, model=model, fallbacks=[(groq_client, groq_model)]).run("hi")

    assert "Failed to connect to local Ollama" in state["error"]
    assert "rejected the API key" in state["error"]
    assert state["metrics"]["cloud_notice"] is None


def test_no_fallback_list_means_local_error_is_returned():
    client, model = ollama(raise_(httpx.ConnectError("refused")))
    state = CopilotGraph(client=client, model=model, fallbacks=[]).run("hi")
    assert "Failed to connect to local Ollama" in state["error"]
    assert state["metrics"]["fallbacks"] == []


def test_later_steps_stay_on_the_fallback_model():
    local_calls = []

    def handler(request):
        local_calls.append(request)
        raise httpx.ConnectError("refused")

    client, model = ollama(handler)
    cloud_calls: list = []
    graph = CopilotGraph(client=client, model=model, fallbacks=[groq(tool_then_text("Healthy.", cloud_calls))])
    state = graph.run("Is the system healthy?")

    assert state["final_response"].strip() == "Healthy."
    assert len(cloud_calls) == 2  # tool step and answer step both on Groq
    assert len(local_calls) == 1  # local was tried once, not again after the tool
    assert len(state["metrics"]["fallbacks"]) == 1


# ---------------------------------------------------------------- cloud notice and logging


def test_cloud_answer_carries_the_cloud_notice():
    client, model = ollama(raise_(httpx.ConnectError("refused")))
    state = CopilotGraph(client=client, model=model, fallbacks=[groq(text_model("Hi."))]).run("hi")
    assert state["metrics"]["cloud_notice"] == (
        "External API result from Groq (`openai/gpt-oss-20b`). This needs an internet connection "
        "and did not come from your local model."
    )


def test_local_answer_has_no_cloud_notice():
    client = OllamaClient(settings=settings(), model_name="qwen2.5:7b")
    state = CopilotGraph(client=client, model=text_model("Local answer."), fallbacks=[groq(text_model("x"))]).run("hi")
    assert state["final_response"].strip() == "Local answer."
    assert state["metrics"]["cloud_notice"] is None
    assert state["metrics"]["fallbacks"] == []
    assert state["metrics"]["provider"] == "ollama"


def test_fallback_is_logged(caplog):
    client, model = ollama(raise_(httpx.ConnectError("refused")))
    with caplog.at_level(logging.WARNING, logger="core.graph"):
        CopilotGraph(client=client, model=model, fallbacks=[groq(text_model("Hi."))]).run("hi")
    assert any("falling back" in r.getMessage() and "groq" in r.getMessage() for r in caplog.records)
    assert not any("test-key" in r.getMessage() for r in caplog.records)  # never log keys


# ---------------------------------------------------------------- default chain from config


def test_default_fallbacks_follow_config_order_and_need_cloud_on_and_a_key():
    order = load_cloud_config().fallback_order
    assert order == ["groq", "openrouter"]

    on_with_keys = settings(CLOUD_ENABLED="true", GROQ_API_KEY="a", OPENROUTER_API_KEY="b")
    assert [c.provider for c in default_fallbacks(on_with_keys)] == ["groq", "openrouter"]

    only_groq_key = settings(CLOUD_ENABLED="true", GROQ_API_KEY="a")
    assert [c.provider for c in default_fallbacks(only_groq_key)] == ["groq"]

    off = settings(CLOUD_ENABLED="false", GROQ_API_KEY="a", OPENROUTER_API_KEY="b")
    assert default_fallbacks(off) == []


def test_local_model_gets_the_first_token_budget_when_fallbacks_exist():
    from openai import Timeout as OpenAITimeout

    client = OllamaClient(settings=settings(), model_name="qwen2.5:7b")
    budget = load_cloud_config().local_first_token_timeout_seconds
    with_fallback = build_agent_model(client, first_token_timeout=budget)
    timeout = with_fallback.client.timeout
    assert isinstance(timeout, OpenAITimeout)
    assert timeout.read == budget
    assert build_agent_model(client).client.timeout.read == client.timeout


def test_openrouter_sends_its_backup_models():
    client, _ = openrouter(None)
    seen = {}

    def handler(request):
        seen.update(json.loads(request.content))
        return httpx.Response(500, json={})

    model = build_agent_model(client, http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    CopilotGraph(client=client, model=model, fallbacks=[]).run("hi")
    assert seen["models"] == [client.model, *client.config.fallback_models]
