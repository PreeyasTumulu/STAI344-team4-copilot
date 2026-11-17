"""Unit tests for the Chat page helpers (COP-46). Pure logic — no Streamlit, no Ollama."""
import sys
import os

# Ensure imports work from repo root
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.components.chat_helpers import (
    STUB_SEARCH_RESULT,
    classify_error,
    extract_sources,
    format_metrics_line,
)


def test_classify_error_covers_each_model_layer_case():
    """Each AC error class maps to a distinct, readable headline (no stack trace)."""
    cases = {
        "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`).": "Can't reach the model",
        "Model 'qwen2.5:7b' not found in Ollama. Run: ollama pull qwen2.5:7b": "Model isn't installed",
        "Request timed out after 60s waiting for Ollama.": "The model timed out",
        "Groq rate limit or quota reached (HTTP 429). Wait a minute and try again.": "Rate limit or quota reached",
        "Cloud models are off. Set CLOUD_ENABLED=true in .env to use Groq.": "Cloud models are off",
        "GROQ_API_KEY is not set. Add it to .env to use Groq.": "Cloud API key problem",
    }
    for message, expected_headline in cases.items():
        icon, headline, hint = classify_error(message)
        assert headline == expected_headline, f"{message!r} -> {headline!r}"
        assert icon and hint  # never empty


def test_classify_error_default_is_safe():
    icon, headline, hint = classify_error(None)
    assert headline == "Something went wrong"
    assert icon and hint


def test_format_metrics_line_full_and_partial():
    line = format_metrics_line(
        {"model": "qwen2.5:7b", "ttft_ms": 412.7, "latency_ms": 1403.2,
         "prompt_tokens": 14, "completion_tokens": 212}
    )
    assert "qwen2.5:7b" in line
    assert "TTFT 413 ms" in line
    assert "1403 ms total" in line
    assert "14 in / 212 out" in line

    # Missing ttft and model -> em dash + fallback model, never raises.
    line2 = format_metrics_line({"latency_ms": 0}, model="llama3.2:3b")
    assert "llama3.2:3b" in line2
    assert "TTFT —" in line2


def test_extract_sources_from_stub_search_result():
    sources = extract_sources([STUB_SEARCH_RESULT])
    assert len(sources) == 3
    assert sources[0] == {"file": "ml_week3.pdf", "page": 4, "score": 0.82}


def test_extract_sources_parses_json_string_observation():
    tool_results = [
        {"tool_name": "search_documents",
         "observation": '[{"filename": "a.pdf", "page": 2, "score": 0.9}]'},
    ]
    sources = extract_sources(tool_results)
    assert sources == [{"file": "a.pdf", "page": 2, "score": 0.9}]


def test_extract_sources_ignores_non_search_tools_and_dedupes():
    tool_results = [
        {"tool_name": "calculate_token_budget", "observation": '{"total_tokens": 10}'},
        {"tool_name": "search_documents",
         "observation": [{"filename": "a.pdf", "page": 1}, {"filename": "a.pdf", "page": 1}]},
    ]
    sources = extract_sources(tool_results)
    assert sources == [{"file": "a.pdf", "page": 1, "score": None}]


def test_extract_sources_empty_when_no_tools():
    assert extract_sources(None) == []
    assert extract_sources([]) == []
