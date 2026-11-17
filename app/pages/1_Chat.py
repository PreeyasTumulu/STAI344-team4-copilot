"""Chat page — the copilot home screen (COP-35 shell; streaming/sources/metrics land in COP-46).

This version wires the chat to the existing cyclic graph (CopilotGraph.run) with a cached
client/graph and a simple per-answer metrics line. COP-46 upgrades it to token streaming,
a sources drawer and readable error states.
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import get_graph, render_sidebar_status

st.set_page_config(page_title="Chat — AI Copilot", page_icon="💬", layout="wide")
render_sidebar_status()

st.title("💬 Chat")
st.caption("Ask about your work, your files, or your day. The copilot asks before risky actions.")

if "chat_history" not in st.session_state:
    st.session_state["chat_history"] = []

# Replay the conversation so far.
for turn in st.session_state["chat_history"]:
    with st.chat_message(turn["role"]):
        st.markdown(turn["content"])
        if turn.get("metrics_line"):
            st.caption(turn["metrics_line"])

prompt = st.chat_input("Type a message…")
if prompt:
    st.session_state["chat_history"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            state = get_graph().run(prompt)

        if state.get("error"):
            st.error(state["error"])
            answer, metrics_line = state["error"], ""
        else:
            answer = state.get("final_response") or "(no response)"
            st.markdown(answer)
            m = state.get("metrics", {})
            metrics_line = (
                f"`{m.get('model', 'ollama')}` · TTFT "
                f"{(m.get('ttft_ms') or 0):.0f} ms · {m.get('latency_ms', 0):.0f} ms total · "
                f"{m.get('prompt_tokens', 0)} in / {m.get('completion_tokens', 0)} out · "
                f"{m.get('steps_taken', 0)} step(s)"
            )
            st.caption(metrics_line)

    st.session_state["chat_history"].append(
        {"role": "assistant", "content": answer, "metrics_line": metrics_line}
    )

if st.session_state["chat_history"]:
    if st.button("Clear conversation"):
        st.session_state["chat_history"] = []
        st.rerun()
