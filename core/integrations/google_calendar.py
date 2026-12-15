"""Google Calendar sync for Bicholia (COP-55, F8).

Design (R8, docs/research/R8-google-calendar-gmail.md):
- OAuth "Desktop app" client with a loopback redirect; plain REST through google-auth's
  AuthorizedSession (google-api-python-client needs protobuf >= 6, which breaks Streamlit 1.32).
- `sync()` pulls the next 60 days into the local `cal_entries` table in data/bicholia.db.
  Everything else (listing, link suggestions) reads only the local copy, so it works offline.
- Every Google call goes through one `session` object (`get`/`post`). COP-61 wraps that session
  in the egress gate (class `data_api`); nothing else in this module touches the network.
- Creating a hold writes to Google, so `create_calendar_hold` is an ACTION tool (Approve/Deny).
- Calendar titles are planner data: tool output must stay with the local model (R13 L4, COP-61).
"""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol

from pydantic import BaseModel, Field

from core.integrations import google_auth
from core.privacy import subject
from core.tools.registry import ToolRisk, ToolSpec
from core.workspace.store import WorkspaceStore

API = "https://www.googleapis.com/calendar/v3"
SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
SYNC_DAYS = 60
DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "google"  # git-ignored
CLIENT_FILE, TOKEN_FILE = DATA_DIR / "client_secret.json", DATA_DIR / "token.json"


class Session(Protocol):
    """The two HTTP calls we need. AuthorizedSession satisfies it; tests pass a fake."""

    def get(self, url: str, params: Optional[dict] = None, **kw: Any) -> Any: ...
    def post(self, url: str, json: Optional[dict] = None, **kw: Any) -> Any: ...


class CalendarError(RuntimeError):
    pass


class CalendarEntry(BaseModel):
    google_id: str
    title: str
    start: datetime
    end: datetime
    all_day: bool = False
    location: Optional[str] = None
    event_id: Optional[str] = None


def connect(client_file: Path = CLIENT_FILE, token_file: Path = TOKEN_FILE) -> Session:
    """Sign in once (browser consent), then reuse the saved token. Needs google-auth-oauthlib."""
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    saved = google_auth.load("calendar", token_file)
    creds = Credentials.from_authorized_user_info(json.loads(saved), SCOPES) if saved else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())  # invalid_grant here = token revoked or 7-day Testing limit (R8 §5.3)
    elif not creds or not creds.valid:
        if not client_file.exists():
            raise CalendarError(f"No OAuth client file at {client_file}. See docs/google-setup.md.")
        creds = InstalledAppFlow.from_client_secrets_file(str(client_file), SCOPES).run_local_server(port=0)
    google_auth.save("calendar", token_file, creds.to_json())
    return AuthorizedSession(creds)


def _parse_time(value: Dict[str, str]) -> tuple[datetime, bool]:
    """Google gives {"dateTime": RFC3339} or {"date": "YYYY-MM-DD"} for all-day entries."""
    if "dateTime" in value:
        return datetime.fromisoformat(value["dateTime"].replace("Z", "+00:00")), False
    local = datetime.combine(date.fromisoformat(value["date"]), time.min).astimezone()
    return local, True


def _utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def _words(text: str) -> set[str]:
    stop = {"the", "and", "for", "with", "call", "meeting", "a", "an", "of", "to", "at", "on"}
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in stop}


class _CalendarHook:
    """Export and erase for the local calendar copy, called by core.privacy.subject (COP-106).

    Calendar entries have no attendee list, so a person is matched by their name in the title.
    """
    name = "google_calendar"

    def __init__(self, store: WorkspaceStore):
        self.store = store

    def _where(self, person: Any) -> tuple:
        name = (person.name or "").strip().lower()
        return ("instr(lower(title), ?) > 0", [name]) if name else ("0", [])

    def _rows(self, where: str, args: list) -> List[Dict[str, Any]]:
        with self.store._get_connection() as conn:
            return [dict(r) for r in conn.execute(f"SELECT * FROM cal_entries WHERE {where}", args)]

    def _erase(self, where: str, args: list) -> Dict[str, Any]:
        with self.store._get_connection() as conn:
            return {"calendar_entries_deleted": conn.execute(f"DELETE FROM cal_entries WHERE {where}", args).rowcount}

    def export_person(self, person: Any) -> Dict[str, Any]:
        return {"entries": self._rows(*self._where(person))}

    def erase_person(self, person: Any) -> Dict[str, Any]:
        return self._erase(*self._where(person))

    def export_event(self, event_id: str) -> Dict[str, Any]:
        return {"entries": self._rows("event_id = ?", [event_id])}

    def erase_event(self, event_id: str) -> Dict[str, Any]:
        return self._erase("event_id = ?", [event_id])


def delete_local_copy(store: WorkspaceStore) -> int:
    """Remove every stored calendar entry (used when Google is disconnected)."""
    try:
        with store._get_connection() as conn:
            conn.execute("DELETE FROM cal_sync")
        return _CalendarHook(store)._erase("1", [])["calendar_entries_deleted"]
    except sqlite3.OperationalError:  # never synced: no table, nothing stored
        return 0


class GoogleCalendar:
    """Local copy of the planner's primary Google Calendar, linked to Bicholia events."""

    def __init__(self, store: WorkspaceStore, session: Optional[Session] = None,
                 calendar_id: str = "primary"):
        self.store = store
        self.session = session
        self.calendar_id = calendar_id
        with store._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cal_entries (
                    google_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    start_utc TEXT NOT NULL,
                    end_utc TEXT NOT NULL,
                    all_day INTEGER NOT NULL DEFAULT 0,
                    location TEXT,
                    event_id TEXT REFERENCES events(id) ON DELETE SET NULL,
                    synced_at TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_cal_start ON cal_entries(start_utc)")
            conn.execute("CREATE TABLE IF NOT EXISTS cal_sync (key TEXT PRIMARY KEY, value TEXT)")
        subject.register_hook(_CalendarHook(store))  # export and erase reach the local copy (COP-106)

    # ------------------------------------------------------------------ Google (network)

    def _session(self) -> Session:
        if self.session is None:
            raise CalendarError("Google Calendar is not connected. Connect it in Settings.")
        return self.session

    @staticmethod
    def _json(resp: Any) -> dict:
        if getattr(resp, "status_code", 200) >= 400:
            raise CalendarError(f"Google Calendar returned {resp.status_code}: {str(getattr(resp, 'text', ''))[:200]}")
        return resp.json()

    def sync(self, days: int = SYNC_DAYS, now: Optional[datetime] = None) -> int:
        """Pull [today, today + days) into the local store. Keeps links; drops entries deleted in Google."""
        now = (now or datetime.now()).astimezone()
        start = datetime.combine(now.date(), time.min).astimezone()
        end = start + timedelta(days=days)
        params = {"timeMin": start.isoformat(), "timeMax": end.isoformat(), "singleEvents": "true",
                  "orderBy": "startTime", "maxResults": 250}
        items: List[dict] = []
        while True:
            page = self._json(self._session().get(f"{API}/calendars/{self.calendar_id}/events", params=params))
            items += [i for i in page.get("items", []) if i.get("status") != "cancelled"]
            if not page.get("nextPageToken"):
                break
            params = {**params, "pageToken": page["nextPageToken"]}

        synced_at = _utc(now)
        with self.store._get_connection() as conn:
            for item in items:
                s, all_day = _parse_time(item["start"])
                e, _ = _parse_time(item["end"])
                conn.execute("""
                    INSERT INTO cal_entries (google_id, title, start_utc, end_utc, all_day, location, synced_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(google_id) DO UPDATE SET title=excluded.title, start_utc=excluded.start_utc,
                        end_utc=excluded.end_utc, all_day=excluded.all_day, location=excluded.location,
                        synced_at=excluded.synced_at
                """, (item["id"], item.get("summary") or "(no title)", _utc(s), _utc(e), int(all_day),
                      item.get("location"), synced_at))
            # Entries in the window that Google no longer returns were deleted or moved out.
            conn.execute("DELETE FROM cal_entries WHERE start_utc >= ? AND start_utc < ? AND synced_at != ?",
                         (_utc(start), _utc(end), synced_at))
            conn.execute("INSERT OR REPLACE INTO cal_sync (key, value) VALUES ('last_sync', ?)", (synced_at,))
        return len(items)

    def create_hold(self, title: str, start: datetime, end: datetime, event_id: Optional[str] = None,
                    description: Optional[str] = None) -> CalendarEntry:
        """Create an event in Google Calendar and keep a linked local copy. Caller must confirm first."""
        if end <= start:
            raise CalendarError("The hold must end after it starts.")
        if event_id and not self.store.get_event(event_id):
            raise CalendarError(f"Event '{event_id}' not found.")
        body = {"summary": title, "start": {"dateTime": start.isoformat()},
                "end": {"dateTime": end.isoformat()}, "description": description or "Created by Bicholia"}
        created = self._json(self._session().post(f"{API}/calendars/{self.calendar_id}/events", json=body))
        entry = CalendarEntry(google_id=created["id"], title=title, start=start, end=end, event_id=event_id)
        with self.store._get_connection() as conn:
            conn.execute("""INSERT OR REPLACE INTO cal_entries
                            (google_id, title, start_utc, end_utc, all_day, location, event_id, synced_at)
                            VALUES (?, ?, ?, ?, 0, NULL, ?, ?)""",
                         (entry.google_id, title, _utc(start), _utc(end), event_id, _utc(datetime.now())))
        return entry

    # ------------------------------------------------------------------ local store (offline)

    def last_sync(self) -> Optional[datetime]:
        with self.store._get_connection() as conn:
            row = conn.execute("SELECT value FROM cal_sync WHERE key = 'last_sync'").fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def list(self, start: datetime, end: datetime, event_id: Optional[str] = None) -> List[CalendarEntry]:
        sql = "SELECT * FROM cal_entries WHERE start_utc < ? AND end_utc > ?"
        args: list = [_utc(end), _utc(start)]
        if event_id:
            sql += " AND event_id = ?"
            args.append(event_id)
        with self.store._get_connection() as conn:
            rows = conn.execute(sql + " ORDER BY start_utc", args).fetchall()
        return [CalendarEntry(google_id=r["google_id"], title=r["title"],
                              start=datetime.fromisoformat(r["start_utc"]).astimezone(),
                              end=datetime.fromisoformat(r["end_utc"]).astimezone(), all_day=bool(r["all_day"]),
                              location=r["location"], event_id=r["event_id"]) for r in rows]

    def link(self, google_id: str, event_id: Optional[str]) -> None:
        """Link a calendar entry to a Bicholia event (None unlinks). Survives later syncs."""
        if event_id and not self.store.get_event(event_id):
            raise CalendarError(f"Event '{event_id}' not found.")
        with self.store._get_connection() as conn:
            if conn.execute("UPDATE cal_entries SET event_id = ? WHERE google_id = ?",
                            (event_id, google_id)).rowcount == 0:
                raise CalendarError(f"Calendar entry '{google_id}' not found. Sync first.")

    def suggest_links(self, min_score: float = 1.0) -> List[Dict[str, Any]]:
        """Suggest an event for each unlinked entry: shared title words (event title, type, client name)
        plus a bonus when the entry falls on the event date or in the week before it."""
        events = self.store.list_events()
        clients = {c.id: c.name for c in self.store.list_clients()}
        far = datetime(1970, 1, 1, tzinfo=timezone.utc), datetime(9999, 1, 1, tzinfo=timezone.utc)
        out = []
        for entry in self.list(*far):
            if entry.event_id:
                continue
            words, best = _words(entry.title), None
            for ev in events:
                score = float(len(words & _words(f"{ev.title} {ev.event_type} {clients.get(ev.client_id, '')}")))
                if ev.event_date:
                    days_before = (ev.event_date - entry.start.date()).days
                    score += 1.0 if days_before == 0 else 0.5 if 0 < days_before <= 7 else 0.0
                if score >= min_score and (best is None or score > best[1]):
                    best = (ev, score)
            if best:
                out.append({"google_id": entry.google_id, "title": entry.title, "event_id": best[0].id,
                            "event_title": best[0].title, "score": best[1]})
        return out


# ---------------------------------------------------------------------- agent tools

class ListCalendarInput(BaseModel):
    start_date: str = Field(description="First day to show, YYYY-MM-DD.")
    end_date: Optional[str] = Field(default=None, description="Last day to show, YYYY-MM-DD (inclusive). Defaults to start_date.")
    event_id: Optional[str] = Field(default=None, description="Only entries linked to this Bicholia event.")


class CreateCalendarHoldInput(BaseModel):
    title: str = Field(description="Title of the hold, e.g. 'Venue walkthrough'.")
    start: str = Field(description="Start, local time, YYYY-MM-DDTHH:MM.")
    end: str = Field(description="End, local time, YYYY-MM-DDTHH:MM.")
    event_id: Optional[str] = Field(default=None, description="Bicholia event this hold belongs to.")
    description: Optional[str] = Field(default=None, description="Optional note on the hold.")


def _local(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.astimezone()


def build_calendar_tools(calendar: GoogleCalendar) -> Dict[str, ToolSpec]:
    """`list_calendar` (read, local copy only) and `create_calendar_hold` (ACTION, writes to Google)."""

    def list_calendar(start_date: str, end_date: Optional[str] = None, event_id: Optional[str] = None) -> str:
        try:
            first = date.fromisoformat(start_date)
            last = date.fromisoformat(end_date) if end_date else first
        except ValueError:
            return "Error: dates must be YYYY-MM-DD."
        start = datetime.combine(first, time.min).astimezone()
        entries = calendar.list(start, datetime.combine(last + timedelta(days=1), time.min).astimezone(), event_id)
        synced = calendar.last_sync()
        note = f" (last synced {synced.astimezone():%d %b %H:%M})" if synced else " (never synced)"
        if not entries:
            return "No calendar entries in that range" + note + "."
        lines = [f"- {'all day' if e.all_day else f'{e.start:%a %d %b %H:%M}-{e.end:%H:%M}'} {e.title}"
                 + (f" [event: {e.event_id}]" if e.event_id else "") for e in entries]
        return "\n".join(lines) + "\n" + note.strip()

    def create_calendar_hold(title: str, start: str, end: str, event_id: Optional[str] = None,
                             description: Optional[str] = None) -> str:
        try:
            entry = calendar.create_hold(title, _local(start), _local(end), event_id, description)
        except (CalendarError, ValueError) as e:
            return f"Error: {e}"
        return json.dumps({"created": entry.google_id, "title": entry.title,
                           "start": entry.start.isoformat(), "end": entry.end.isoformat(),
                           "event_id": entry.event_id})

    return {
        "list_calendar": ToolSpec(ListCalendarInput, ToolRisk.READ_ONLY,
                                  "List the planner's Google Calendar entries for a date range from the "
                                  "local copy, optionally only those linked to one event.", list_calendar),
        "create_calendar_hold": ToolSpec(CreateCalendarHoldInput, ToolRisk.ACTION,
                                         "Block time in the planner's Google Calendar (e.g. a venue "
                                         "walkthrough or vendor call). Needs the planner's approval.",
                                         create_calendar_hold),
    }
