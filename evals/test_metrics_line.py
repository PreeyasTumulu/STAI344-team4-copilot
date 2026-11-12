"""The chat metrics line shows which model answered and any fallback (COP-7)."""
import os
import sys

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.components.chat_helpers import format_metrics_line

BASE = {"latency_ms": 1500.0, "ttft_ms": 400.0, "steps_taken": 2, "prompt_tokens": 120, "completion_tokens": 30,
        "model": "qwen2.5:7b", "provider": "ollama", "fallbacks": []}


def test_local_answer_shows_model_and_numbers():
    line = format_metrics_line(BASE)
    assert line == "`qwen2.5:7b` · TTFT 400 ms · 1500 ms total · 120 in / 30 out"


def test_fallback_answer_says_what_it_fell_back_from():
    metrics = {**BASE, "model": "openai/gpt-oss-20b", "provider": "groq",
               "fallbacks": [{"from": "ollama/qwen2.5:7b", "to": "groq/openai/gpt-oss-20b", "reason": "x"}]}
    assert format_metrics_line(metrics).startswith("`openai/gpt-oss-20b` (groq, fallback from ollama/qwen2.5:7b) ·")


def test_missing_ttft_is_shown_as_dash():
    assert "TTFT — ·" in format_metrics_line({**BASE, "ttft_ms": None})
