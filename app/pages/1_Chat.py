"""Chat page — streaming answers, sources, metrics and readable errors (COP-46 / U-02).

Two modes:
- **Fast (streamed):** genuine token-by-token streaming straight from the model
  (``OllamaClient.stream_tokens``) with a real time-to-first-token.
- **Agent (tools + sources):** the cyclic ``CopilotGraph`` runs tools, then the final answer is
  rendered with a typewriter stream and any ``search_documents`` citations are listed below it.

Errors from the model layer are shown as a readable headline + hint, never a stack trace.

When a run pauses (an ACTION tool to confirm, or the privacy prompt before data leaves the laptop,
COP-61), the question is shown as a card with buttons and the run continues with `graph.resume`.

The event chosen in the header switcher is passed to the agent as the active event (COP-91), so
"what's pending?" is scoped to it.

Voice (COP-125): tap the mic, speak, and the words appear in a box to check and edit. Nothing is
sent until the planner presses Send. The clip is turned into text on this laptop (core/voice/stt.py).
"""
import hashlib
import os
import sys
import time
from typing import Optional

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st
import yaml

from app.components.chat_helpers import (
    STUB_SEARCH_RESULT,
    classify_error,
    extract_sources,
    format_metrics_line,
)
from app.components.resources import get_client, get_graph, get_workspace_store, render_sidebar_status
from app.components.theme import active_event_id, render_event_header
from core.config import get_settings
from core.privacy import egress
from core.llm.base import RateLimitError
from core.voice import stt

render_sidebar_status()
_events = get_workspace_store().list_events()
render_event_header(_events)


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
        except egress.exceptions.HTTPError:
            captured["error"] = f"Model '{client.model}' not found in Ollama. Run: ollama pull {client.model}"
        except egress.exceptions.Timeout:
            captured["error"] = f"Request timed out after {client.timeout:g}s waiting for Ollama."
        except egress.exceptions.ConnectionError:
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


def _render_agent_answer(state: dict, record: dict, demo_sources: bool) -> None:
    """Render a finished agent run and fill `record` for the chat history."""
    if state.get("error"):
        _render_error(state["error"])
        record["error"] = state["error"]
        return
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


def _ask_card(ask: dict):
    """The question a paused run is waiting on. Returns the user's answer, or None until they click."""
    with st.container(border=True):
        if ask.get("kind") == "egress":
            # Privacy prompt (R13 5.2): nothing has been sent yet.
            st.markdown("**🔒 Your data is about to leave this laptop**")
            st.markdown(ask["message"])
            if ask.get("reason"):
                st.caption(f"Why: the local model could not answer ({ask['reason']}).")
            if ask.get("redacted_preview"):
                # COP-96: names, phones, emails and bank numbers are swapped for placeholders first;
                # the real values are put back in the answer on this laptop.
                with st.expander("Exactly what will be sent (personal data replaced)"):
                    st.code(ask["redacted_preview"], language=None, wrap_lines=True)
            st.caption(f"{ask['label']} may store it under its own terms. Every call is in the egress log.")
            labels = ask["choice_labels"]
            cols = st.columns(len(ask["choices"]))
            for col, choice in zip(cols, ask["choices"]):
                if col.button(labels[choice], key=f"egress_{choice}", type="primary" if choice == "deny" else "secondary"):
                    return choice
            return None
        st.markdown(f"**Confirm action:** `{ask.get('tool')}`")
        for arg, name in (ask.get("matched") or {}).items():
            st.markdown(f"{arg.removesuffix('_id').title()}: **{name}**")
        st.json(ask.get("args") or {})
        approve, deny = st.columns(2)
        if approve.button("Approve", key="tool_approve", type="primary"):
            return True
        if deny.button("Deny", key="tool_deny"):
            return False
    return None


def _voice_box() -> Optional[str]:
    """Mic, then an editable transcript. Returns the text once the planner presses Send."""
    status = stt.status()
    if status != "ready":
        where = ("Run `pip install -r requirements.txt` to add it." if status == "no_engine"
                 else "Download the speech model once under Settings → Voice input.")
        st.caption(f"🎙️ Voice input is off. {where}")
        return None

    round_ = st.session_state.setdefault("voice_round", 0)
    clip = st.audio_input("🎙️ Speak instead", key=f"voice_clip_{round_}",
                          help="Tap to record, tap again to stop. It is turned into text on this "
                               "laptop and nothing is sent until you press Send.")
    if clip is not None:
        audio = clip.getvalue()
        digest = hashlib.sha256(audio).hexdigest()
        if digest != st.session_state.get("voice_digest"):  # a new recording, not a rerun
            st.session_state["voice_digest"] = digest
            try:
                with st.spinner("Turning your words into text…"):
                    text = stt.transcribe(audio)
            except stt.VoiceUnavailable as exc:
                st.warning(str(exc))
                text = ""
            else:
                if not text:
                    st.info("I didn't catch anything. Try recording again.")
            if text:
                st.session_state["voice_draft"] = text

    if "voice_draft" not in st.session_state:
        return None
    with st.container(border=True):
        text = st.text_area("Check the words, then send", value=st.session_state["voice_draft"],
                            key=f"voice_text_{round_}")
        send, discard = st.columns(2)
        if send.button("Send", key="voice_send", type="primary", disabled=not text.strip()):
            st.session_state.pop("voice_draft", None)
            st.session_state["voice_round"] = round_ + 1  # fresh mic and box next time
            return text.strip()
        if discard.button("Discard", key="voice_discard"):
            st.session_state.pop("voice_draft", None)
            st.session_state["voice_round"] = round_ + 1
            st.rerun()
    return None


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

voice_prompt = _voice_box()
prompt = st.chat_input("Type a message…") or voice_prompt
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
                # COP-91: the event chosen in the header switcher scopes the run. Tools that take an
                # event_id default to it, and the trace is filed under it.
                state = get_graph().run(prompt, active_event_id=active_event_id(_events))
            if state.get("pending_confirmation"):
                # Paused: the card below asks, and the answer is added once the user replies.
                st.session_state["pending_run"] = {"thread_id": state["thread_id"],
                                                   "ask": state["pending_confirmation"]}
                record = None
            else:
                _render_agent_answer(state, record, demo_sources)

    if record is not None:
        st.session_state["chat_history"].append(record)
        if voice_prompt:
            st.rerun()  # clears the sent transcript box; the answer is redrawn from history
    else:
        st.rerun()

pending = st.session_state.get("pending_run")
if pending:
    decision = _ask_card(pending["ask"])
    if decision is not None:
        with st.spinner("Continuing…"):
            state = get_graph().resume(pending["thread_id"], decision)
        if state.get("pending_confirmation"):  # e.g. a tool to confirm after the privacy prompt
            st.session_state["pending_run"] = {"thread_id": state["thread_id"], "ask": state["pending_confirmation"]}
        else:
            st.session_state.pop("pending_run", None)
            record = {"role": "assistant", "content": "", "sources": [], "metrics_line": "", "error": None}
            with st.chat_message("assistant"):
                _render_agent_answer(state, record, demo_sources)
            st.session_state["chat_history"].append(record)
        st.rerun()

if st.session_state["chat_history"] and st.button("Clear conversation"):
    st.session_state["chat_history"] = []
    st.session_state.pop("pending_run", None)
    st.rerun()
