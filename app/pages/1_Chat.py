"""Chat page — streaming answers, sources, metrics and readable errors (COP-46 / U-02).

Two modes:
- **Fast (streamed):** genuine token-by-token streaming straight from the model
  (``OllamaClient.stream_tokens``) with a real time-to-first-token.
- **Agent (tools + sources):** the cyclic ``CopilotGraph`` runs tools, then the final answer is
  rendered with a typewriter stream and any ``search_documents`` citations are listed below it.

Errors from the model layer are shown as a readable headline + hint, never a stack trace.
"""
import os
import sys
import time

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import requests
import streamlit as st
import yaml

from app.components.chat_helpers import (
    STUB_SEARCH_RESULT,
    classify_error,
    extract_sources,
    format_metrics_line,
)
from app.components.resources import get_client, get_graph, render_sidebar_status
from core.config import get_settings
from core.llm.base import RateLimitError

st.set_page_config(page_title="Chat — AI Copilot", page_icon="💬", layout="wide")
render_sidebar_status()


@st.cache_data(show_spinner=False)
def _baseline_system_prompt() -> str:
    """Baseline system prompt for the fast/direct path (prompts/v1_system.yaml)."""
    path = get_settings().prompt_system_path
    if not os.path.isabs(path):
        path = os.path.join(_ROOT, path)
    try:
        with open(path, "r") as fh:
            return (yaml.safe_load(fh) or {}).get("system_prompt", "")
    except FileNotFoundError:
        return ""


def _stream_fast(prompt: str):
    """Yield real tokens from the model; capture metrics/errors in `captured` (side channel)."""
    captured: dict = {}
    client = get_client()

    def generator():
        try:
            for token, meta in client.stream_tokens(prompt, _baseline_system_prompt()):
                if meta is not None:
                    captured["metrics"] = meta
                if token:
                    yield token
        except RateLimitError as exc:
            captured["error"] = str(exc)
        except requests.exceptions.HTTPError:
            captured["error"] = f"Model '{client.model}' not found in Ollama. Run: ollama pull {client.model}"
        except requests.exceptions.Timeout:
            captured["error"] = f"Request timed out after {client.timeout:g}s waiting for Ollama."
        except requests.exceptions.ConnectionError:
            captured["error"] = "Failed to connect to local Ollama. Ensure daemon is running (`ollama serve`)."
        except Exception as exc:  # last-resort: still readable, no stack trace in the UI
            captured["error"] = f"Generation failed: {exc}"

    return generator, captured


def _typewriter(text: str):
    """Render an already-complete answer (agent mode) with a streamed feel."""
    for word in text.split(" "):
        yield word + " "
        time.sleep(0.01)


def _render_sources(sources: list) -> None:
    if not sources:
        st.caption("No sources for this answer. Document citations appear here once COP-6 wires "
                   "`search_documents` into the agent.")
        return
    with st.expander(f"▸ Sources ({len(sources)})", expanded=False):
        for src in sources:
            page = f" · p.{src['page']}" if src.get("page") is not None else ""
            score = f" · {src['score']:.2f}" if isinstance(src.get("score"), (int, float)) else ""
            st.markdown(f"- `{src['file']}`{page}{score}")


def _render_error(message: str) -> None:
    icon, headline, hint = classify_error(message)
    st.error(f"{icon} **{headline}** — {hint}")
    st.caption(message)  # the model layer's own one-line message (not a traceback)


def _render_turn(turn: dict) -> None:
    """Re-render one assistant turn from history (content, sources, metrics or error)."""
    if turn.get("error"):
        _render_error(turn["error"])
        return
    st.markdown(turn["content"])
    if turn.get("cloud_notice"):
        st.info(turn["cloud_notice"])
    _render_sources(turn.get("sources", []))
    if turn.get("metrics_line"):
        st.caption(turn["metrics_line"])


st.title("💬 Chat")
st.caption("Ask about your work, your files, or your day. The copilot asks before risky actions.")

left, right = st.columns([3, 2])
with left:
    mode = st.radio("Mode", ["Agent (tools + sources)", "Fast (streamed)"], horizontal=True,
                    label_visibility="collapsed")
with right:
    demo_sources = st.toggle("Demo sources (stub)", value=False,
                             help="Inject a stub search_documents result so the sources drawer "
                                  "can be shown before COP-6 merges.")

if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []

for turn in st.session_state["chat_history"]:
    with st.chat_message(turn["role"]):
        if turn["role"] == "assistant":
            _render_turn(turn)
        else:
            st.markdown(turn["content"])

prompt = st.chat_input("Type a message…")
if prompt:
    st.session_state["chat_history"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        record = {"role": "assistant", "content": "", "sources": [], "metrics_line": "", "error": None}

        if mode.startswith("Fast"):
            generator, captured = _stream_fast(prompt)
            answer = st.write_stream(generator())
            if captured.get("error"):
                _render_error(captured["error"])
                record["error"] = captured["error"]
            else:
                record["content"] = answer
                sources = [STUB_SEARCH_RESULT] if demo_sources else []
                record["sources"] = extract_sources(sources)
                _render_sources(record["sources"])
                record["metrics_line"] = format_metrics_line(captured.get("metrics"), get_client().model)
                st.caption(record["metrics_line"])
        else:
            with st.spinner("Thinking…"):
                state = get_graph().run(prompt)
            if state.get("error"):
                _render_error(state["error"])
                record["error"] = state["error"]
            else:
                answer = state.get("final_response") or "(no response)"
                record["content"] = st.write_stream(_typewriter(answer))
                # PRD F6: answers from a cloud model, including fallbacks, say so (COP-7).
                notice = (state.get("metrics") or {}).get("cloud_notice")
                if notice:
                    st.info(notice)
                    record["cloud_notice"] = notice
                tool_results = list(state.get("tool_results") or [])
                if demo_sources:
                    tool_results.append(STUB_SEARCH_RESULT)
                record["sources"] = extract_sources(tool_results)
                _render_sources(record["sources"])
                record["metrics_line"] = format_metrics_line(state.get("metrics"), get_client().model)
                st.caption(record["metrics_line"])

    st.session_state["chat_history"].append(record)

if st.session_state["chat_history"] and st.button("Clear conversation"):
    st.session_state["chat_history"] = []
    st.rerun()
