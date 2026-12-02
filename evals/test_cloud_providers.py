"""COP-38 (F6-01): Groq and OpenRouter providers. All HTTP is mocked; no real keys are used."""
import json
import os
import sys
import time
from unittest.mock import MagicMock, patch

import pytest
import requests

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.config import AppSettings, cloud_enabled, load_cloud_config
from core.llm import GroqClient, OllamaClient, OpenRouterClient, get_client

FAKE_KEY = "gsk_test_not_a_real_key_123"


@pytest.fixture(autouse=True)
def no_real_cloud_env(monkeypatch):
    """core.config calls load_dotenv(), so clear anything a local .env put in the environment."""
    for name in ("CLOUD_ENABLED", "GROQ_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def cloud_consent(egress_gate):
    """These tests are about the HTTP client, so the user has already said "Always" for both
    providers. What happens without consent is tested in test_egress.py and below."""
    egress_gate.record("groq", "always")
    egress_gate.record("openrouter", "always")


def settings(**overrides):
    values = {"CLOUD_ENABLED": True, "GROQ_API_KEY": FAKE_KEY, "OPENROUTER_API_KEY": FAKE_KEY}
    values.update(overrides)
    return AppSettings(_env_file=None, **values)


def sse(*chunks):
    lines = [b"data: " + json.dumps(c).encode() for c in chunks]
    return lines + [b"data: [DONE]"]


def fake_response(status=200, lines=(), body=None, headers=None):
    response = MagicMock()
    response.status_code = status
    response.headers = headers or {}
    response.iter_lines.return_value = iter(lines)
    response.json.return_value = body or {}
    return response


def delta(text, model=None):
    chunk = {"choices": [{"delta": {"content": text}}]}
    if model:
        chunk["model"] = model
    return chunk


def assert_standard_result(res):
    assert set(res) == {"ok", "text", "error", "metrics"}
    assert set(res["metrics"]) == {
        "latency_ms", "ttft_ms", "prompt_tokens", "completion_tokens", "model", "provider"
    }


# --- Configuration -----------------------------------------------------------------------

def test_cloud_is_off_by_default():
    assert load_cloud_config().enabled is False
    assert cloud_enabled(AppSettings(_env_file=None)) is False


def test_env_turns_cloud_on_over_yaml():
    assert cloud_enabled(AppSettings(_env_file=None, CLOUD_ENABLED=True)) is True


def test_yaml_has_r5_models():
    cloud = load_cloud_config()
    assert cloud.providers["groq"].model == "openai/gpt-oss-20b"
    assert cloud.providers["openrouter"].model == "nvidia/nemotron-3-ultra-550b-a55b:free"
    assert cloud.providers["openrouter"].fallback_models == ["openrouter/free"]
    assert cloud.providers["openrouter"].first_token_timeout_seconds == 10


def test_get_client_returns_each_provider():
    s = settings()
    assert isinstance(get_client("ollama", s), OllamaClient)
    assert isinstance(get_client("groq", s), GroqClient)
    assert isinstance(get_client("openrouter", s), OpenRouterClient)
    with pytest.raises(ValueError):
        get_client("gemini", s)


# --- Success path ------------------------------------------------------------------------

def test_groq_success_returns_standard_result():
    lines = sse(
        delta("Paris ", model="openai/gpt-oss-20b"),
        delta("is the capital."),
        {"choices": [], "x_groq": {"usage": {"prompt_tokens": 21, "completion_tokens": 6}}},
    )
    with patch("requests.post", return_value=fake_response(lines=lines)) as post:
        res = GroqClient(settings=settings()).generate("Capital of France?", "Be brief.")

    assert_standard_result(res)
    assert res["ok"] is True and res["error"] is None
    assert res["text"] == "Paris is the capital."
    m = res["metrics"]
    assert m["provider"] == "groq" and m["model"] == "openai/gpt-oss-20b"
    assert m["prompt_tokens"] == 21 and m["completion_tokens"] == 6
    assert m["ttft_ms"] is not None and 0 <= m["ttft_ms"] <= m["latency_ms"]

    args, kwargs = post.call_args
    assert args[0] == "https://api.groq.com/openai/v1/chat/completions"
    assert kwargs["stream"] is True
    assert kwargs["headers"]["Authorization"] == f"Bearer {FAKE_KEY}"
    assert kwargs["json"]["messages"][0] == {"role": "system", "content": "Be brief."}


def test_openrouter_sends_backup_models_and_reports_served_model():
    lines = sse(delta("Hi", model="openrouter/free"), {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 1}})
    with patch("requests.post", return_value=fake_response(lines=lines)) as post:
        res = OpenRouterClient(settings=settings()).generate("Hello")

    payload = post.call_args.kwargs["json"]
    assert payload["models"] == ["nvidia/nemotron-3-ultra-550b-a55b:free", "openrouter/free"]
    assert post.call_args.args[0] == "https://openrouter.ai/api/v1/chat/completions"
    assert res["ok"] is True
    assert res["metrics"]["model"] == "openrouter/free"
    assert res["metrics"]["provider"] == "openrouter"


def test_keepalive_comments_are_ignored():
    lines = [b": OPENROUTER PROCESSING", b""] + sse(delta("ok"))
    with patch("requests.post", return_value=fake_response(lines=lines)):
        res = OpenRouterClient(settings=settings()).generate("ping")
    assert res["ok"] is True and res["text"] == "ok"


# --- Off by default and missing key: no HTTP call at all ---------------------------------

def test_disabled_cloud_makes_no_request():
    with patch("requests.post") as post:
        res = GroqClient(settings=AppSettings(_env_file=None, GROQ_API_KEY=FAKE_KEY)).generate("hi")
    post.assert_not_called()
    assert_standard_result(res)
    assert res["ok"] is False and "CLOUD_ENABLED" in res["error"]


@pytest.mark.parametrize("client_cls,key_env", [(GroqClient, "GROQ_API_KEY"), (OpenRouterClient, "OPENROUTER_API_KEY")])
def test_missing_key_is_readable(client_cls, key_env):
    with patch("requests.post") as post:
        res = client_cls(settings=settings(**{key_env: ""})).generate("hi")
    post.assert_not_called()
    assert res["ok"] is False and key_env in res["error"] and ".env" in res["error"]


# --- Readable errors ---------------------------------------------------------------------

def test_rate_limit_429_mentions_retry_after():
    response = fake_response(
        status=429, headers={"Retry-After": "7"}, body={"error": {"message": "Rate limit reached for tokens per minute"}}
    )
    with patch("requests.post", return_value=response):
        res = GroqClient(settings=settings()).generate("hi")
    assert res["ok"] is False
    assert "rate limit or quota" in res["error"] and "7 s" in res["error"]


def test_bad_key_401_does_not_leak_key():
    with patch("requests.post", return_value=fake_response(status=401)):
        client = GroqClient(settings=settings())
        res = client.generate("hi")
    assert "rejected the API key" in res["error"] and "GROQ_API_KEY" in res["error"]
    assert FAKE_KEY not in json.dumps(res)
    assert FAKE_KEY not in repr(client)
    assert FAKE_KEY not in repr(client.settings)


def test_unknown_model_404():
    with patch("requests.post", return_value=fake_response(status=404)):
        res = GroqClient(settings=settings(), model_name="llama-3.3-70b-versatile").generate("hi")
    assert "does not offer model 'llama-3.3-70b-versatile'" in res["error"]


def test_error_inside_stream_after_200():
    lines = sse({"error": {"code": 429, "message": "temporarily rate-limited upstream"}})
    with patch("requests.post", return_value=fake_response(lines=lines)):
        res = OpenRouterClient(settings=settings()).generate("hi")
    assert res["ok"] is False and "rate limit" in res["error"]


def test_connect_timeout():
    with patch("requests.post", side_effect=requests.exceptions.ConnectTimeout()):
        res = OpenRouterClient(settings=settings()).generate("hi")
    assert res["ok"] is False and "first-token timeout" in res["error"]


def test_read_timeout_while_streaming_is_reported_as_timeout():
    response = fake_response()
    response.iter_lines.side_effect = requests.exceptions.ConnectionError("Read timed out. (read timeout=10)")
    with patch("requests.post", return_value=response):
        res = OpenRouterClient(settings=settings()).generate("hi")
    assert "within 10 s" in res["error"]


def test_first_token_timeout_with_only_keepalives():
    def slow_keepalives():
        for _ in range(5):
            time.sleep(0.02)
            yield b": OPENROUTER PROCESSING"

    client = OpenRouterClient(settings=settings())
    client.first_token_timeout = 0.03
    response = fake_response()
    response.iter_lines.return_value = slow_keepalives()
    with patch("requests.post", return_value=response):
        res = client.generate("hi")
    assert res["ok"] is False and "first-token timeout" in res["error"]
    response.close.assert_called_once()


def test_no_internet():
    with patch("requests.post", side_effect=requests.exceptions.ConnectionError("Name resolution failed")):
        res = GroqClient(settings=settings()).generate("hi")
    assert "Could not reach Groq" in res["error"]


def test_empty_answer_is_an_error():
    with patch("requests.post", return_value=fake_response(lines=sse({"choices": [{"delta": {"reasoning": "hmm"}}]}))):
        res = GroqClient(settings=settings()).generate("hi")
    assert res["ok"] is False and "empty answer" in res["error"]


def test_ollama_result_has_same_shape():
    response = MagicMock(status_code=200)
    response.json.return_value = {
        "response": "ok", "prompt_eval_count": 4, "eval_count": 1, "total_duration": 300_000_000,
        "load_duration": 50_000_000, "prompt_eval_duration": 30_000_000,
    }
    with patch("requests.post", return_value=response):
        res = OllamaClient(settings=settings()).generate("hi")
    assert_standard_result(res)
    assert res["metrics"]["provider"] == "ollama"
    assert res["metrics"]["ttft_ms"] == 80.0


# --- Egress gate (COP-61) ----------------------------------------------------------------

def test_without_consent_nothing_is_sent_and_the_error_says_why(egress_gate):
    egress_gate.revoke("groq")
    with patch("requests.post") as post:
        res = GroqClient(settings=settings()).generate("Capital of France?")
    post.assert_not_called()
    assert res["ok"] is False
    assert "Groq needs your OK" in res["error"] and "Nothing was sent" in res["error"]
    assert egress_gate.read_log()[-1]["decision"] == "blocked_ask"


def test_allow_once_lets_one_call_through_and_logs_it(egress_gate):
    egress_gate.revoke("groq")
    lines = sse(delta("Paris."), {"choices": [], "usage": {"prompt_tokens": 3, "completion_tokens": 1}})
    with patch("requests.post", return_value=fake_response(lines=lines)), egress_gate.allow_once("groq"):
        res = GroqClient(settings=settings()).generate("Capital of France?")
    assert res["ok"] is True
    entry = egress_gate.read_log()[-1]
    assert entry["class"] == "external_ai" and entry["dest"] == "api.groq.com"
    assert entry["decision"] == "allow_once" and entry["bytes_out"] > 0
    assert FAKE_KEY not in json.dumps(egress_gate.read_log())  # the key is never logged
    assert egress_gate.needs_consent("groq")  # once means once
