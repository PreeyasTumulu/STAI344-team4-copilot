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
from app.components.theme import active_event_id, render_event_header
from core.integrations import weather
from core.workspace.models import AssignmentStatus, Note
from core.workspace.today import (
    event_countdowns,
    open_tasks,
    payments_due,
    today_agenda,
    vendors_awaiting_reply,
)

render_sidebar_status()
store = get_workspace_store()
profile = load_profile()

all_events = store.list_events()
render_event_header(all_events)

st.title("🗓️ Today")

today = dt.date.today()
active_id = active_event_id(all_events)
active_event = next((e for e in all_events if e.id == active_id), None)

currency = profile.get("currency", "INR")

default_order = ["agenda", "countdowns", "payments", "vendors", "tasks"]
widget_order: list[str] = st.session_state.get(
    "widget_order", profile.get("widget_order", default_order)
)


# ---- Widget renderers ---------------------------------------------------------

def _widget_agenda() -> None:
    with st.container(border=True):
        st.markdown("**📅 Today's agenda**")
        agenda_items = today_agenda(store, event_id=active_id, for_date=today)
        if agenda_items:
            for item in agenda_items[:6]:
                who = f" · {item['vendor_name']}" if item.get("vendor_name") else ""
                call = f" (call {item['call_time']})" if item.get("call_time") else ""
                st.markdown(f"- **{item['time']}** · {item['title']}{who}{call}")
        else:
            upcoming = event_countdowns(store, event_id=active_id, reference_date=today, limit=5)
            if upcoming:
                for e in upcoming:
                    label = "today" if e["days_left"] == 0 else f"in {e['days_left']}d"
                    dt_str = dt.date.fromisoformat(e["event_date"]).strftime("%d %b")
                    st.markdown(f"- **{e['title']}** · {dt_str} ({label})")
            else:
                st.caption("No calendar items or upcoming events.")


def _widget_countdowns() -> None:
    with st.container(border=True):
        st.markdown("**⏳ Event countdowns**")
        future = event_countdowns(store, event_id=active_id, reference_date=today, limit=4)
        if future:
            for e in future:
                st.html(f'<span class="bi-big">{e["days_left"]}</span>&nbsp; days · {e["title"]}')
        else:
            st.caption("No upcoming events to count down.")


def _widget_payments() -> None:
    with st.container(border=True):
        st.markdown("**💸 Payments due (7 days)**")
        pending = payments_due(store, days=7, event_id=active_id, reference_date=today)
        if pending:
            for p in pending:
                evt_label = p["event_title"] or "unknown event"
                due_str = dt.date.fromisoformat(p["due_date"]).strftime("%d %b") if p["due_date"] else "no date"
                st.markdown(f"- {currency} {p['amount']:,.0f} · {evt_label} · due {due_str}")
        else:
            st.caption("No payments due in the next 7 days. ✅")


def _draft_reply_ui(gmail_id: str) -> None:
    """Draft reply (COP-117): the local model writes it, the planner edits it and copies it or opens
    Gmail compose. Nothing is sent from here."""
    from core.integrations import mail_draft
    from core.integrations.gmail_inbox import GmailInbox

    key = f"draft_{gmail_id}"
    if st.button("Draft reply", key=f"btn_{key}"):
        try:
            with st.spinner("Writing with the local model..."):
                st.session_state[key] = mail_draft.draft_reply(
                    GmailInbox(store), gmail_id, mail_draft.ollama_writer())
        except Exception as exc:
            st.error(f"Could not write the draft: {exc}")
    draft = st.session_state.get(key)
    if draft:
        if draft.warning:
            st.warning(draft.warning)
        text = st.text_area("Edit the draft", draft.body, key=f"text_{key}", height=180)
        st.code(text, language=None)  # the copy button in the corner copies it
        st.link_button("Open in Gmail compose", mail_draft.mailto_link(draft.to, draft.subject, text))
        st.caption("Bicholia never sends email. Check the draft before you send it yourself.")


def _widget_vendors() -> None:
    with st.container(border=True):
        st.markdown("**🤝 Vendors awaiting reply**")
        email_replies = vendors_awaiting_reply(store, event_id=active_id)
        assignments = store.list_assignments(event_id=active_id)
        waiting = [
            a for a in assignments
            if a.status in (AssignmentStatus.INQUIRY, AssignmentStatus.QUOTED)
        ]
        if email_replies:
            for r in email_replies[:5]:
                st.markdown(f"- **{r['vendor_name']}** · {r['subject']} ({r['intent']})")
                _draft_reply_ui(r["gmail_id"])
        elif waiting:
            for a in waiting:
                vendor = store.get_vendor(a.vendor_id)
                vname = vendor.name if vendor else a.vendor_id
                st.markdown(f"- {vname} · {a.status.value}")
        else:
            st.caption("No vendors awaiting reply for the active event.")


def _widget_tasks() -> None:
    with st.container(border=True):
        st.markdown("**✅ My tasks**")
        tasks = open_tasks(store, event_id=active_id, limit=6)
        if tasks:
            for task in tasks:
                col_check, col_label = st.columns([1, 10])
                done = col_check.checkbox("", key=f"task_{task['task_id']}", value=False)
                col_label.markdown(task["title"])
                if done:
                    store.set_task_done(task["task_id"], True)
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

# ---- Weather for outdoor events (COP-76) -------------------------------------
outdoor = [e for e in weather.outdoor_events(store, today) if not active_id or e.id == active_id]
if outdoor:
    with st.container(border=True):
        st.markdown("**🌦️ Weather for outdoor events**")
        if st.button("Update forecast", help="Sends only the city name and event date to Open-Meteo."):
            for problem in weather.refresh(store, today):
                st.warning(problem)
        saved = weather.forecasts(store, event_id=active_id, today=today)
        for item in saved:
            st.markdown(f"- {weather.describe(item)}")
            st.caption(f"Fetched {item['fetched_at'].replace('T', ' ')}")
        if not saved:
            st.caption("No saved forecast yet.")
        st.caption(weather.CREDIT)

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
        st.caption("Select an active event above to capture a note."
                   if all_events else "Create an event on the Events page to capture notes for it.")
