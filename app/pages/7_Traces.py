"""Traces and egress audit (PRD X2, COP-83; storage decided in R11).

Two views of the same runs: what the agent did for each answer (model, tool calls, timings), and
every call that left the laptop (egress log, COP-61). Both filter by event and by connector, and
an egress line made during a chat links back to its answer through `trace_id`.
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import get_workspace_store, render_sidebar_status
from core.observability import traces
from core.privacy import egress

render_sidebar_status()

st.title("🔎 Traces")
st.caption(
    "What the assistant did for each answer, and every call that left this laptop. "
    "Stored only on this laptop; answers and documents are never saved here."
)

try:
    events = get_workspace_store().list_events()
except Exception:
    events = []
event_titles = {e.id: e.title for e in events}

f_event, f_conn = st.columns(2)
with f_event:
    event_choice = st.selectbox("Event", ["All events"] + list(event_titles), key="trace_event",
                                format_func=lambda v: event_titles.get(v, v))
with f_conn:
    connector_choice = st.selectbox("Connector", ["All connectors", *traces.CONNECTORS], key="trace_connector")
event_id = None if event_choice == "All events" else event_choice
connector = None if connector_choice == "All connectors" else connector_choice


def _ms(value) -> str:
    if value is None:
        return "–"
    return f"{value / 1000:.1f} s" if value >= 1000 else f"{value:.0f} ms"


answers_tab, egress_tab = st.tabs(["Answers", "Outside calls"])

# ---- Answers ------------------------------------------------------------------------
with answers_tab:
    rows = traces.get_store().recent(limit=50, event_id=event_id, connector=connector)
    if not rows:
        st.info("No answers recorded yet. Ask something in Chat (Agent mode) and it appears here.")
    for t in rows:
        icon = {"answered": "✅", "error": "⚠️", "kept_local": "🔒"}.get(t["status"], "•")
        when = t["ts"][:16].replace("T", " ")
        title = f"{icon} {when} · {t['query'] or '(question removed by retention)'}"
        with st.expander(title):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("First token", _ms(t["ttft_ms"]))
            c2.metric("Total", _ms(t["latency_ms"]))
            c3.metric("Tool calls", len(t["tool_calls"]))
            c4.metric("Tokens in / out", f"{t['prompt_tokens'] or 0} / {t['completion_tokens'] or 0}")
            st.caption(
                f"Model `{t['model'] or '?'}` ({t['provider'] or '?'}) · steps {t['steps'] or 0}"
                + (f" · event {event_titles.get(t['event_id'], t['event_id'])}" if t["event_id"] else "")
                + f" · connectors: {', '.join(t['connectors'])}"
            )
            if t["fallbacks"]:
                for fb in t["fallbacks"]:
                    st.caption(f"Fell back from {fb.get('from')} to {fb.get('to')}: {fb.get('reason')}")
            if t["egress"]:
                st.caption(f"Privacy prompt answer: `{t['egress']}`")
            if t["error"]:
                st.error(t["error"])
            if t["tool_calls"]:
                st.dataframe(
                    [{
                        "#": c["seq"] + 1,
                        "tool": c["tool_name"],
                        "arguments": ", ".join(f"{k}={v}" for k, v in c["args"].items() if v not in (None, "")),
                        "result": "declined" if c["declined"] else "error" if c["error"] else "ok",
                        "time": _ms(c["duration_ms"]),
                    } for c in t["tool_calls"]],
                    hide_index=True, width="stretch",
                )
    if rows and st.button("Clear traces", key="clear_traces"):
        traces.get_store().clear()
        st.rerun()

# ---- Outside calls (egress log) --------------------------------------------------------
with egress_tab:
    lines = list(reversed(egress.get_gate().read_log()))
    if event_id:
        lines = [l for l in lines if l.get("event_id") == event_id]
    if connector:
        lines = [l for l in lines
                 if traces.connector_of_destination(l.get("destination"), l.get("purpose", "")) == connector]
    if not lines:
        st.info("No outside calls match. Local model calls are never logged here: they don't leave the laptop.")
    else:
        st.caption(f"{len(lines)} calls · newest first · only the host is logged, never what was sent")
        st.dataframe(
            [{
                "time": (l.get("ts") or "")[:19].replace("T", " "),
                "destination": l.get("dest"),
                "connector": traces.connector_of_destination(l.get("destination"), l.get("purpose", "")) or "Other",
                "purpose": l.get("purpose"),
                "consent": l.get("decision"),
                "event": event_titles.get(l.get("event_id"), l.get("event_id") or ""),
                "bytes out": l.get("bytes_out"),
                "answer": "yes" if l.get("trace_id") else "",
            } for l in lines[:200]],
            hide_index=True, width="stretch",
        )
