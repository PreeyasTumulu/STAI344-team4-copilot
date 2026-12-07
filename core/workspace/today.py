"""Today dashboard workspace query layer (COP-85).

Provides plain-data local queries backing the Today dashboard widgets (COP-68) without
touching external APIs or network connections. Every query reads only from the local SQLite
workspace database and accepts an optional ``event_id`` to scope results when an event is
selected in the top switcher.

Contract — function names and return shapes:

1. ``today_agenda(store, event_id=None, for_date=None) -> List[Dict[str, Any]]``
   Combines local Google Calendar entries (``cal_entries``) and run-of-show items
   (``timeline_items``) scheduled for ``for_date`` (defaults to ``date.today()``), sorted by
   ``time`` ascending.
   Item shape::

       {
           "source": "calendar" | "timeline",
           "id": str,
           "time": str,              # "HH:MM" or "All day"
           "title": str,
           "event_id": Optional[str],
           "event_title": Optional[str],
           "vendor_id": Optional[str],
           "vendor_name": Optional[str],
           "call_time": Optional[str],
           "location": Optional[str],
           "all_day": bool,
       }

2. ``payments_due(store, days=7, event_id=None, reference_date=None) -> List[Dict[str, Any]]``
   Pending or overdue payments due on or before ``reference_date + timedelta(days=days)``,
   sorted by ``due_date`` ascending.
   Item shape::

       {
           "payment_id": str,
           "event_id": Optional[str],
           "event_title": Optional[str],
           "assignment_id": str,
           "vendor_id": Optional[str],
           "vendor_name": Optional[str],
           "amount": float,
           "due_date": Optional[str],  # ISO YYYY-MM-DD
           "days_until_due": Optional[int],
           "status": str,              # "pending" | "overdue"
           "notes": Optional[str],
       }

3. ``vendors_awaiting_reply(store, event_id=None) -> List[Dict[str, Any]]``
   Vendor email threads in the local Gmail inbox table (``emails``, COP-56) whose latest
   message is inbound and flagged ``needs_reply=True``. Returns ``[]`` if no Gmail data is
   present locally.
   Item shape::

       {
           "gmail_id": str,
           "thread_id": str,
           "vendor_id": Optional[str],
           "vendor_name": str,
           "subject": str,
           "received_utc": str,
           "event_id": Optional[str],
           "event_title": Optional[str],
           "intent": str,
           "summary": str,
           "amounts": List[float],
       }

4. ``event_countdowns(store, event_id=None, reference_date=None, limit=None) -> List[Dict[str, Any]]``
   Upcoming and same-day events (``event_date >= reference_date``), sorted by nearest date.
   Item shape::

       {
           "event_id": str,
           "title": str,
           "event_type": str,
           "event_date": str,          # ISO YYYY-MM-DD
           "days_left": int,
           "venue": Optional[str],
           "status": str,
       }

5. ``open_tasks(store, event_id=None, limit=None) -> List[Dict[str, Any]]``
   Incomplete checklist tasks (``is_done=False``), sorted by ``due_date`` ascending.
   Item shape::

       {
           "task_id": str,
           "event_id": str,
           "event_title": Optional[str],
           "title": str,
           "due_date": Optional[str],
           "owner": Optional[str],
           "notes": Optional[str],
       }

6. ``today_snapshot(store, event_id=None, days=7, for_date=None) -> Dict[str, Any]``
   Returns ``{"agenda": ..., "payments_due": ..., "vendor_replies": ..., "countdowns": ..., "tasks": ...}``.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from core.workspace.models import EventStatus, PaymentStatus
from core.workspace.store import WorkspaceStore


def _table_exists(conn: Any, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table_name,),
    ).fetchone()
    return row is not None


def _event_map(store: WorkspaceStore) -> Dict[str, Any]:
    return {e.id: e for e in store.list_events() if e.id}


def _vendor_map(store: WorkspaceStore) -> Dict[str, Any]:
    return {v.id: v for v in store.list_vendors() if v.id}


def today_agenda(
    store: WorkspaceStore,
    event_id: Optional[str] = None,
    for_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Returns today's combined agenda from local Google Calendar entries and event timeline items."""
    target_date = for_date or date.today()
    events_by_id = _event_map(store)
    vendors_by_id = _vendor_map(store)
    items: List[Dict[str, Any]] = []

    # 1. Local calendar entries (COP-55) overlapping target_date
    day_start = datetime.combine(target_date, time.min).astimezone().astimezone(timezone.utc).isoformat()
    day_end = datetime.combine(target_date + timedelta(days=1), time.min).astimezone().astimezone(timezone.utc).isoformat()
    with store._get_connection() as conn:
        if _table_exists(conn, "cal_entries"):
            sql = "SELECT * FROM cal_entries WHERE start_utc < ? AND end_utc > ?"
            params: List[Any] = [day_end, day_start]
            if event_id is not None:
                sql += " AND event_id = ?"
                params.append(event_id)
            rows = conn.execute(sql + " ORDER BY start_utc ASC", params).fetchall()
            for r in rows:
                start_dt = datetime.fromisoformat(r["start_utc"]).astimezone()
                evt = events_by_id.get(r["event_id"]) if r["event_id"] else None
                items.append({
                    "source": "calendar",
                    "id": r["google_id"],
                    "time": "All day" if r["all_day"] else start_dt.strftime("%H:%M"),
                    "title": r["title"],
                    "event_id": r["event_id"],
                    "event_title": evt.title if evt else None,
                    "vendor_id": None,
                    "vendor_name": None,
                    "call_time": None,
                    "location": r["location"],
                    "all_day": bool(r["all_day"]),
                })

    # 2. Event timeline items (COP-78) for events occurring on target_date
    target_events = (
        [events_by_id[event_id]] if (event_id and event_id in events_by_id)
        else ([] if event_id else list(events_by_id.values()))
    )
    for evt in target_events:
        if evt.event_date != target_date or not evt.id:
            continue
        for tl in store.list_timeline_items(event_id=evt.id):
            vnd = vendors_by_id.get(tl.vendor_id) if tl.vendor_id else None
            items.append({
                "source": "timeline",
                "id": tl.id or "",
                "time": tl.time,
                "title": tl.title,
                "event_id": evt.id,
                "event_title": evt.title,
                "vendor_id": tl.vendor_id,
                "vendor_name": vnd.name if vnd else None,
                "call_time": tl.call_time,
                "location": evt.venue,
                "all_day": False,
            })

    items.sort(key=lambda x: ("" if x["all_day"] else x["time"], x["title"]))
    return items


def payments_due(
    store: WorkspaceStore,
    days: int = 7,
    event_id: Optional[str] = None,
    reference_date: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Returns pending or overdue payments due within the next `days` days."""
    ref = reference_date or date.today()
    cutoff = ref + timedelta(days=days)
    events_by_id = _event_map(store)
    vendors_by_id = _vendor_map(store)
    assignments_by_id = {a.id: a for a in store.list_assignments(event_id=event_id) if a.id}

    all_payments = store.list_payments(event_id=event_id)
    out: List[Dict[str, Any]] = []
    for p in all_payments:
        if p.status in (PaymentStatus.PAID, PaymentStatus.CANCELLED):
            continue
        if p.due_date and p.due_date > cutoff:
            continue
        asg = assignments_by_id.get(p.assignment_id) or store.get_assignment(p.assignment_id)
        vid = asg.vendor_id if asg else None
        vnd = vendors_by_id.get(vid) if vid else None
        evt = events_by_id.get(p.event_id) if p.event_id else None
        delta = (p.due_date - ref).days if p.due_date else None
        out.append({
            "payment_id": p.id or "",
            "event_id": p.event_id,
            "event_title": evt.title if evt else None,
            "assignment_id": p.assignment_id,
            "vendor_id": vid,
            "vendor_name": vnd.name if vnd else None,
            "amount": float(p.amount),
            "due_date": p.due_date.isoformat() if p.due_date else None,
            "days_until_due": delta,
            "status": p.status.value if hasattr(p.status, "value") else str(p.status),
            "notes": p.notes,
        })
    return out


def vendors_awaiting_reply(
    store: WorkspaceStore,
    event_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Returns Gmail vendor threads awaiting a reply from local `emails` table (COP-56)."""
    events_by_id = _event_map(store)
    vendors_by_id = _vendor_map(store)
    with store._get_connection() as conn:
        if not _table_exists(conn, "emails"):
            return []
        rows = conn.execute(
            """SELECT e.* FROM emails e
               WHERE e.received_utc = (SELECT MAX(received_utc) FROM emails x WHERE x.thread_id = e.thread_id)
                 AND e.inbound = 1 AND e.extraction IS NOT NULL
               ORDER BY e.received_utc ASC"""
        ).fetchall()

    out: List[Dict[str, Any]] = []
    for r in rows:
        try:
            ex = json.loads(r["extraction"])
        except Exception:
            continue
        if not ex.get("needs_reply"):
            continue
        if event_id is not None and r["event_id"] != event_id:
            continue
        vnd = vendors_by_id.get(r["vendor_id"]) if r["vendor_id"] else None
        evt = events_by_id.get(r["event_id"]) if r["event_id"] else None
        out.append({
            "gmail_id": r["gmail_id"],
            "thread_id": r["thread_id"],
            "vendor_id": r["vendor_id"],
            "vendor_name": vnd.name if vnd else (r["sender"] or "Unknown vendor"),
            "subject": r["subject"] or "",
            "received_utc": r["received_utc"],
            "event_id": r["event_id"],
            "event_title": evt.title if evt else None,
            "intent": ex.get("intent", "other"),
            "summary": ex.get("summary", ""),
            "amounts": list(ex.get("amounts") or []),
        })
    return out


def event_countdowns(
    store: WorkspaceStore,
    event_id: Optional[str] = None,
    reference_date: Optional[date] = None,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Returns upcoming and today's active events sorted by nearest event_date."""
    ref = reference_date or date.today()
    events = [store.get_event(event_id)] if event_id else store.list_events()
    out: List[Dict[str, Any]] = []
    for evt in events:
        if evt is None or not evt.event_date or evt.event_date < ref:
            continue
        if evt.status in (EventStatus.CANCELLED, EventStatus.COMPLETED, EventStatus.DONE):
            continue
        out.append({
            "event_id": evt.id or "",
            "title": evt.title,
            "event_type": evt.event_type,
            "event_date": evt.event_date.isoformat(),
            "days_left": (evt.event_date - ref).days,
            "venue": evt.venue,
            "status": evt.status.value if hasattr(evt.status, "value") else str(evt.status),
        })
    out.sort(key=lambda e: (e["days_left"], e["title"]))
    return out[:limit] if limit is not None else out


def open_tasks(
    store: WorkspaceStore,
    event_id: Optional[str] = None,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Returns incomplete checklist tasks sorted by due date ascending."""
    events_by_id = _event_map(store)
    tasks = store.list_tasks(event_id=event_id, is_done=False)
    out: List[Dict[str, Any]] = []
    for t in tasks:
        evt = events_by_id.get(t.event_id)
        out.append({
            "task_id": t.id or "",
            "event_id": t.event_id,
            "event_title": evt.title if evt else None,
            "title": t.title,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "owner": t.owner,
            "notes": t.notes,
        })
    return out[:limit] if limit is not None else out


def today_snapshot(
    store: WorkspaceStore,
    event_id: Optional[str] = None,
    days: int = 7,
    for_date: Optional[date] = None,
) -> Dict[str, Any]:
    """Convenience wrapper returning all five Today dashboard widget datasets."""
    return {
        "agenda": today_agenda(store, event_id=event_id, for_date=for_date),
        "payments_due": payments_due(store, days=days, event_id=event_id, reference_date=for_date),
        "vendor_replies": vendors_awaiting_reply(store, event_id=event_id),
        "countdowns": event_countdowns(store, event_id=event_id, reference_date=for_date),
        "tasks": open_tasks(store, event_id=event_id),
    }
