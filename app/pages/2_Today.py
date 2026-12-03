"""Today dashboard — agenda, countdowns, payments due, vendor replies, tasks (COP-68 / U-11)."""
import datetime as dt
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.profile import load_profile
from app.components.resources import get_workspace_store, render_sidebar_status
from app.components.theme import render_event_header
from core.workspace.models import AssignmentStatus, Note, PaymentStatus

render_sidebar_status()
store = get_workspace_store()
profile = load_profile()

all_events = store.list_events()
render_event_header(all_events)

st.title("🗓️ Today")

today = dt.date.today()
active_title = st.session_state.get("active_event")
active_event = next((e for e in all_events if e.title == active_title), None)
active_id = active_event.id if active_event else None

currency = profile.get("currency", "INR")

default_order = ["agenda", "countdowns", "payments", "vendors", "tasks"]
widget_order: list[str] = st.session_state.get(
    "widget_order", profile.get("widget_order", default_order)
)


# ---- Widget renderers ---------------------------------------------------------

def _widget_agenda() -> None:
    with st.container(border=True):
        st.markdown("**📅 Today's agenda**")
        upcoming = [e for e in all_events if e.event_date and e.event_date >= today]
        upcoming.sort(key=lambda e: e.event_date)
        if upcoming:
            for e in upcoming[:5]:
                days = (e.event_date - today).days
                label = "today" if days == 0 else f"in {days}d"
                st.markdown(f"- **{e.title}** · {e.event_date.strftime('%d %b')} ({label})")
        else:
            st.caption("No upcoming events.")


def _widget_countdowns() -> None:
    with st.container(border=True):
        st.markdown("**⏳ Event countdowns**")
        future = [e for e in all_events if e.event_date and e.event_date >= today]
        future.sort(key=lambda e: e.event_date)
        if future:
            for e in future[:4]:
                days = (e.event_date - today).days
                st.html(f'<span class="bi-big">{days}</span>&nbsp; days · {e.title}')
        else:
            st.caption("No upcoming events to count down.")


def _widget_payments() -> None:
    with st.container(border=True):
        st.markdown("**💸 Payments due (7 days)**")
        due = store.list_payments_due(days=7)
        pending = [p for p in due if p.status == PaymentStatus.PENDING]
        if pending:
            for p in pending:
                evt = next((e for e in all_events if e.id == p.event_id), None)
                evt_label = evt.title if evt else "unknown event"
                due_str = p.due_date.strftime("%d %b") if p.due_date else "no date"
                st.markdown(f"- {currency} {p.amount:,.0f} · {evt_label} · due {due_str}")
        else:
            st.caption("No payments due in the next 7 days. ✅")


def _widget_vendors() -> None:
    with st.container(border=True):
        st.markdown("**🤝 Vendors awaiting reply**")
        assignments = store.list_assignments(event_id=active_id)
        waiting = [
            a for a in assignments
            if a.status in (AssignmentStatus.INQUIRY, AssignmentStatus.QUOTED)
        ]
        if waiting:
            for a in waiting:
                vendor = store.get_vendor(a.vendor_id)
                vname = vendor.name if vendor else a.vendor_id
                st.markdown(f"- {vname} · {a.status.value}")
        else:
            st.caption("No vendors awaiting reply for the active event.")


def _widget_tasks() -> None:
    with st.container(border=True):
        st.markdown("**✅ My tasks**")
        tasks = store.list_tasks(event_id=active_id, is_done=False)
        if tasks:
            for task in tasks[:6]:
                col_check, col_label = st.columns([1, 10])
                done = col_check.checkbox("", key=f"task_{task.id}", value=False)
                col_label.markdown(task.title)
                if done:
                    store.set_task_done(task.id, True)
                    st.rerun()
        else:
            st.caption("No open tasks for the active event.")


_RENDERERS = {
    "agenda":     _widget_agenda,
    "countdowns": _widget_countdowns,
    "payments":   _widget_payments,
    "vendors":    _widget_vendors,
    "tasks":      _widget_tasks,
}

# ---- 2-column grid (stacks to 1 column on phone via CSS) ----------------------
visible = [w for w in widget_order if w in _RENDERERS]
for row_start in range(0, len(visible), 2):
    cols = st.columns(2)
    for col, key in zip(cols, visible[row_start:row_start + 2]):
        with col:
            _RENDERERS[key]()

# ---- Quick capture -----------------------------------------------------------
st.divider()
with st.expander("📝 Quick capture"):
    if active_event:
        note_text = st.text_area(
            "Note", placeholder=f"Note for {active_event.title}…",
            label_visibility="collapsed",
        )
        if st.button("Save note", disabled=not note_text.strip()):
            store.create_note(Note(event_id=active_id, content=note_text.strip()))
            st.success("Note saved.")
            st.rerun()
    else:
        st.caption("Select an active event above to capture a note.")
