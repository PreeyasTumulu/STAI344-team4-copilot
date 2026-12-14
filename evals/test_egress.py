"""Egress gate (COP-61, X3): consent, audit log, the graph's privacy prompt and the import guard.

Design: docs/research/R13-local-first-architecture.md section 5. No real network: requests.post
is patched and models are scripted. Every test gets its own gate in a temp folder (conftest.py).
"""
import ast
import asyncio
import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from core.config import AppSettings
from core.graph import CopilotGraph
from core.llm import GroqClient, OllamaClient, OpenRouterClient
from core.llm.agent_model import build_agent_model
from core.privacy import egress
from core.privacy.egress import ConsentRequired, DestClass, EgressDenied, EgressGate, classify

ROOT = Path(__file__).resolve().parents[1]
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


@pytest.fixture(autouse=True)
def no_real_cloud_env(monkeypatch):
    for name in ("GROQ_API_KEY", "OPENROUTER_API_KEY", "CLOUD_ENABLED"):
        monkeypatch.delenv(name, raising=False)


def ok_response():
    response = MagicMock()
    response.status_code = 200
    return response


# ---------------------------------------------------------------- classes (R13 5.1)


@pytest.mark.parametrize("destination, url, expected", [
    ("ollama", "http://localhost:11434/api/chat", DestClass.LOCAL),
    ("ollama", "http://127.0.0.1:11434/api/chat", DestClass.LOCAL),
    ("ollama", "http://192.168.1.20:11434/api/chat", DestClass.LOCAL),  # home network
    ("ollama", "https://ollama.example.com/api/chat", DestClass.EXTERNAL_AI),  # remote Ollama is not local
    ("groq", GROQ_URL, DestClass.EXTERNAL_AI),
    ("openrouter", "https://openrouter.ai/api/v1/chat/completions", DestClass.EXTERNAL_AI),
    ("google", "https://gmail.googleapis.com/gmail/v1/users/me/messages", DestClass.DATA_API),
    ("weather", "https://api.open-meteo.com/v1/forecast", DestClass.PUBLIC_WEB),
    ("anything", "http://localhost:8501/", DestClass.LOCAL),
])
def test_destinations_are_classed_as_in_r13(destination, url, expected):
    assert classify(destination, url) == expected


# ---------------------------------------------------------------- consent and the log


def test_local_calls_go_out_without_asking_and_are_not_logged(egress_gate):
    with patch("requests.post", return_value=ok_response()) as post:
        egress.request("ollama", "chat", "your prompt", url="http://localhost:11434/api/generate", json={"a": 1})
    post.assert_called_once()
    assert egress_gate.read_log() == []


def test_external_ai_without_consent_is_stopped_before_sending(egress_gate):
    with patch("requests.post") as post, pytest.raises(ConsentRequired) as stopped:
        egress.request("groq", "chat", "your prompt (12 characters)", url=GROQ_URL, json={"q": "hi"})
    post.assert_not_called()
    prompt = stopped.value.prompt()
    assert prompt["kind"] == "egress" and prompt["destination"] == "groq"
    assert prompt["choice_labels"] == {"allow_once": "Allow once", "always": "Always for Groq",
                                       "deny": "Keep it local"}
    assert "your prompt (12 characters)" in prompt["message"] and "Groq" in prompt["message"]
    assert egress_gate.read_log()[-1]["decision"] == "blocked_ask"


def test_always_is_stored_in_privacy_json_and_survives_a_restart(egress_gate):
    egress_gate.record("groq", "always")
    saved = json.loads(egress_gate.privacy_path.read_text())
    assert "groq" in saved["always"]

    restarted = EgressGate(egress_gate.data_dir)
    assert not restarted.needs_consent("groq")
    with patch("requests.post", return_value=ok_response()) as post:
        restarted.request("groq", "chat", "x", url=GROQ_URL, json={})
    post.assert_called_once()

    restarted.revoke("groq")
    assert restarted.needs_consent("groq")


def test_allow_once_for_external_ai_is_not_remembered(egress_gate):
    egress_gate.record("groq", "allow_once")
    assert egress_gate.needs_consent("groq")
    with egress_gate.allow_once("groq"):
        assert not egress_gate.needs_consent("groq")
    assert egress_gate.needs_consent("groq")


def test_data_api_asks_once_when_connecting_then_logs_every_call(egress_gate):
    url = "https://www.googleapis.com/calendar/v3/calendars/primary/events?pageToken=SECRET"
    assert egress_gate.needs_consent("google", url)
    egress_gate.record("google", "allow_once")  # connecting = the one time R13 asks
    assert not egress_gate.needs_consent("google", url)
    with patch("requests.get", return_value=ok_response()):
        egress.request("google", "calendar sync", "nothing", url=url, method="GET")
        egress.request("google", "calendar sync", "nothing", url=url, method="GET")
    log = egress_gate.read_log()
    assert [l["class"] for l in log] == ["data_api", "data_api"]
    assert "SECRET" not in json.dumps(log)  # only the host is logged, never path or query


def test_public_web_without_user_data_goes_out_but_with_user_data_asks(egress_gate):
    url = "https://api.open-meteo.com/v1/forecast?latitude=15.5"
    with patch("requests.get", return_value=ok_response()) as get:
        egress.request("weather", "morning brief", "a city name", url=url, method="GET", contains_user_data=False)
    get.assert_called_once()
    assert egress_gate.read_log()[-1]["decision"] == "allowed"
    with pytest.raises(ConsentRequired):
        egress.request("weather", "search", "a client name", url=url, method="GET", contains_user_data=True)


def test_strict_local_mode_refuses_everything_that_leaves(egress_gate):
    egress_gate.record("groq", "always")
    egress_gate.set_mode("strict_local")
    with patch("requests.post") as post, pytest.raises(EgressDenied):
        egress.request("groq", "chat", "x", url=GROQ_URL, json={})
    post.assert_not_called()
    with patch("requests.post", return_value=ok_response()):  # local still works
        egress.request("ollama", "chat", "x", url="http://localhost:11434/api/generate", json={})


def test_audit_log_line_has_the_r13_fields(egress_gate):
    egress_gate.record("groq", "always")
    with patch("requests.post", return_value=ok_response()):
        egress.request("groq", "chat fallback", "x", url=GROQ_URL, json={"q": "hello"}, event_id="evt_mehta")
    line = egress_gate.read_log()[-1]
    assert {"ts", "class", "dest", "purpose", "event_id", "bytes_out", "decision"} <= set(line)
    assert line["dest"] == "api.groq.com" and line["purpose"] == "chat fallback"
    assert line["event_id"] == "evt_mehta" and line["decision"] == "always"
    assert line["bytes_out"] == len(json.dumps({"q": "hello"}))


# ---------------------------------------------------------------- the httpx hooks (agent model)


def _hooked_client(destination, handler):
    return httpx.AsyncClient(transport=httpx.MockTransport(handler),
                             event_hooks=egress.httpx_event_hooks(destination, "chat"))


def test_httpx_hook_stops_unconsented_calls_and_logs_allowed_ones(egress_gate):
    sent = []

    def handler(request):
        sent.append(request)
        return httpx.Response(200, json={})

    async def call():
        async with _hooked_client("groq", handler) as client:
            await client.post(GROQ_URL, json={"q": "hi"})

    with pytest.raises(ConsentRequired):
        asyncio.run(call())
    assert sent == []

    egress_gate.record("groq", "always")
    asyncio.run(call())
    assert len(sent) == 1
    assert egress_gate.read_log()[-1]["bytes_out"] == len(sent[0].content)


def test_agent_model_uses_the_gate_by_default():
    groq = GroqClient(settings=AppSettings(_env_file=None, GROQ_API_KEY="k"), enabled=True)
    hooks = build_agent_model(groq).client._client.event_hooks["request"]
    assert hooks, "the agent model's HTTP client must carry the egress hook"


# ---------------------------------------------------------------- the privacy prompt in the graph


def settings():
    return AppSettings(_env_file=None, RATE_LIMIT_PER_MINUTE=100)


def failing_ollama():
    client = OllamaClient(settings=settings(), model_name="qwen2.5:7b")

    def refuse(request):
        raise httpx.ConnectError("refused")

    return client, build_agent_model(client, http_client=httpx.AsyncClient(transport=httpx.MockTransport(refuse)))


def text_model(text, calls):
    async def stream(messages, info):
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
    return GroqClient(settings=AppSettings(_env_file=None, GROQ_API_KEY="k", RATE_LIMIT_PER_MINUTE=100),
                      enabled=True), model


def openrouter(model):
    return OpenRouterClient(settings=AppSettings(_env_file=None, OPENROUTER_API_KEY="k",
                                                 RATE_LIMIT_PER_MINUTE=100), enabled=True), model


def fallback_graph(cloud_calls, model_factory=text_model):
    client, model = failing_ollama()
    return CopilotGraph(client=client, model=model,
                        fallbacks=[groq(model_factory("Answer from Groq.", cloud_calls))])


def test_fallback_asks_before_switching_and_sends_nothing_yet():
    cloud_calls = []
    state = fallback_graph(cloud_calls).run("Which vendors are unpaid for the Mehta wedding?")

    ask = state["pending_confirmation"]
    assert ask["kind"] == "egress" and ask["destination"] == "groq" and ask["class"] == "external_ai"
    assert ask["purpose"] == "chat fallback"
    assert "Failed to connect to local Ollama" in ask["reason"]
    # The message describes the data; only the redacted preview shows it, exactly as it would be sent
    # (COP-96). No workspace people here, so the question goes as typed.
    assert "Mehta" not in json.dumps({k: v for k, v in ask.items() if k != "redacted_preview"})
    assert ask["redacted_preview"] == "Which vendors are unpaid for the Mehta wedding?"
    assert ask["payload_summary"] == "your question (47 characters)"
    assert cloud_calls == []
    assert state["final_response"] is None


def test_allow_once_answers_from_groq_and_asks_again_next_time(egress_gate):
    cloud_calls = []
    graph = fallback_graph(cloud_calls)
    state = graph.run("hi")
    state = graph.resume(state["thread_id"], "allow_once")

    assert state["final_response"].strip() == "Answer from Groq."
    assert state["metrics"]["provider"] == "groq" and state["metrics"]["egress"] == "allow_once"
    assert state["metrics"]["cloud_notice"]
    assert len(state["metrics"]["fallbacks"]) == 1
    assert "groq" not in egress_gate.settings()["always"]
    assert graph.run("hi again")["pending_confirmation"]["destination"] == "groq"


def test_always_is_remembered_so_the_next_fallback_does_not_ask(egress_gate):
    cloud_calls = []
    graph = fallback_graph(cloud_calls)
    state = graph.resume(graph.run("hi")["thread_id"], "always")
    assert state["final_response"].strip() == "Answer from Groq."
    assert "groq" in egress_gate.settings()["always"]

    second = graph.run("hi again")
    assert second["pending_confirmation"] is None
    assert second["final_response"].strip() == "Answer from Groq."


def test_keep_it_local_sends_nothing_and_explains(egress_gate):
    cloud_calls = []
    client, model = failing_ollama()
    graph = CopilotGraph(client=client, model=model, fallbacks=[
        groq(text_model("x", cloud_calls)), openrouter(text_model("y", cloud_calls))])
    state = graph.resume(graph.run("hi")["thread_id"], "deny")

    assert cloud_calls == []
    assert state["pending_confirmation"] is None  # does not go on to ask about OpenRouter
    assert state["final_response"].startswith("Kept it local: nothing was sent to Groq.")
    assert "Failed to connect to local Ollama" in state["final_response"]
    assert state["metrics"]["egress"] == "kept_local"
    assert egress_gate.read_log()[-1]["decision"] == "deny"


@pytest.mark.parametrize("answer", [False, None, "nonsense"])
def test_anything_but_an_allow_keeps_it_local(answer):
    cloud_calls = []
    graph = fallback_graph(cloud_calls)
    state = graph.resume(graph.run("hi")["thread_id"], answer)
    assert cloud_calls == [] and state["final_response"].startswith("Kept it local")


def test_one_allow_covers_every_step_of_the_run():
    cloud_calls = []
    graph = fallback_graph(cloud_calls, tool_then_text)
    state = graph.resume(graph.run("Is the system healthy?")["thread_id"], "allow_once")
    assert state["pending_confirmation"] is None
    assert len(cloud_calls) == 2  # tool step and answer step, one prompt
    assert state["final_response"].strip() == "Answer from Groq."


def test_cloud_as_the_main_model_asks_before_the_first_call():
    cloud_calls = []
    client, model = groq(text_model("Hi from Groq.", cloud_calls))
    graph = CopilotGraph(client=client, model=model, fallbacks=[])
    state = graph.run("hi")
    assert state["pending_confirmation"]["purpose"] == "chat"
    assert "reason" not in state["pending_confirmation"]
    assert cloud_calls == []
    assert graph.resume(state["thread_id"], True)["final_response"].strip() == "Hi from Groq."


def test_local_answers_never_ask(egress_gate):
    calls = []
    client = OllamaClient(settings=settings(), model_name="qwen2.5:7b")
    graph = CopilotGraph(client=client, model=text_model("Local answer.", calls),
                         fallbacks=[groq(text_model("x", []))])
    state = graph.run("hi")
    assert state["pending_confirmation"] is None
    assert state["final_response"].strip() == "Local answer."
    assert egress_gate.read_log() == []


def test_strict_local_mode_ends_the_fallback_without_asking(egress_gate):
    egress_gate.set_mode("strict_local")
    cloud_calls = []
    state = fallback_graph(cloud_calls).run("hi")
    assert cloud_calls == []
    assert state["pending_confirmation"] is None
    assert "Failed to connect to local Ollama" in state["error"]


# ---------------------------------------------------------------- import guard


# Network libraries. Only core/privacy/egress.py may import them.
NETWORK_MODULES = {"requests", "httpx", "aiohttp", "urllib3", "urllib.request", "http.client", "socket",
                   "google.auth.transport.requests"}
GATE = "core/privacy/egress.py"
# Files still on their own HTTP path, with the ticket that moves them onto the gate. The test
# below fails once a file no longer needs its entry, so this list only shrinks.
PENDING = {
    "core/integrations/google_calendar.py": "COP-71",
    "core/integrations/gmail_inbox.py": "COP-71",
}


def _network_imports(path: Path):
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
        found += [n for n in names if any(n == m or n.startswith(m + ".") for m in NETWORK_MODULES)]
    return found


def _app_files():
    for folder in ("core", "app", "scripts"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            yield path.relative_to(ROOT).as_posix(), path


def test_no_module_imports_a_network_library_outside_the_gate():
    offenders = {rel: imports for rel, path in _app_files()
                 if rel != GATE and rel not in PENDING and (imports := _network_imports(path))}
    assert offenders == {}, (
        f"Network calls must go through core/privacy/egress.py (COP-61). Found: {offenders}. "
        "Use egress.request(...) and egress.exceptions instead."
    )


def test_pending_list_only_holds_files_that_still_need_it():
    stale = [rel for rel in PENDING if not _network_imports(ROOT / rel)]
    assert stale == [], f"These files are on the gate now; remove them from PENDING: {stale}"


def test_the_guard_catches_a_direct_import(tmp_path):
    bad = tmp_path / "bad.py"
    bad.write_text("import requests\nfrom httpx import AsyncClient\nfrom urllib.parse import urlparse\n")
    assert _network_imports(bad) == ["requests", "httpx", "httpx.AsyncClient"]
