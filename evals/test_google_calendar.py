"""Tests for the Google Calendar sync (COP-55) with a fake Google API: no network, no OAuth."""
import json
from datetime import date, datetime, timedelta

import pytest

from core.integrations.google_calendar import (
    CalendarError, CreateCalendarHoldInput, GoogleCalendar, ListCalendarInput, build_calendar_tools,
)
from core.tools.registry import ToolRisk
from core.workspace.models import Client, Event
from core.workspace.store import WorkspaceStore

NOW = datetime(2026, 11, 23, 8, 0).astimezone()


class FakeResponse:
    def __init__(self, data, status_code=200):
        self._data, self.status_code, self.text = data, status_code, json.dumps(data)

    def json(self):
        return self._data


class FakeGoogle:
    """Serves `pages` for event listing (one per call, following nextPageToken) and records posts."""

    def __init__(self, items=None, pages=None, status_code=200):
        self.pages = pages or [{"items": items or []}]
        self.status_code = status_code
        self.gets, self.posts = [], []

    def get(self, url, params=None, **kw):
        self.gets.append((url, dict(params or {})))
        token = (params or {}).get("pageToken")
        return FakeResponse(self.pages[int(token) if token else 0], self.status_code)

    def post(self, url, json=None, **kw):
        self.posts.append((url, json))
        return FakeResponse({"id": f"new{len(self.posts)}", **(json or {})}, self.status_code)


class Offline:
    def get(self, *a, **kw):
        raise AssertionError("network used")

    post = get


def item(gid, title, day, hour=10, hours=1, all_day=False):
    d = NOW.date() + timedelta(days=day)
    if all_day:
        return {"id": gid, "summary": title, "start": {"date": d.isoformat()},
                "end": {"date": (d + timedelta(days=1)).isoformat()}}
    s = datetime(d.year, d.month, d.day, hour).astimezone()
    return {"id": gid, "summary": title, "start": {"dateTime": s.isoformat()},
            "end": {"dateTime": (s + timedelta(hours=hours)).isoformat()}}


@pytest.fixture
def store(tmp_path):
    return WorkspaceStore(str(tmp_path / "bicholia.db"))


@pytest.fixture
def mehta(store):
    client = store.create_client(Client(name="Anjali Mehta"))
    return store.create_event(Event(title="Mehta wedding", client_id=client.id,
                                    event_date=NOW.date() + timedelta(days=12)))


def day_range(day=0, days=1):
    start = datetime.combine(NOW.date() + timedelta(days=day), datetime.min.time()).astimezone()
    return start, start + timedelta(days=days)


def test_sync_pulls_60_days_into_local_store(store):
    google = FakeGoogle([item("a", "Budget call", 0), item("b", "Tasting", 1, 15), item("c", "Holiday", 2, all_day=True)])
    cal = GoogleCalendar(store, google)
    assert cal.sync(now=NOW) == 3
    url, params = google.gets[0]
    assert url.endswith("/calendars/primary/events")
    assert params["singleEvents"] == "true"
    span = datetime.fromisoformat(params["timeMax"]) - datetime.fromisoformat(params["timeMin"])
    assert span == timedelta(days=60)
    assert [e.title for e in cal.list(*day_range(0, 3))] == ["Budget call", "Tasting", "Holiday"]
    assert cal.list(*day_range(2))[0].all_day is True
    assert cal.last_sync() is not None


def test_sync_follows_pages_and_skips_cancelled(store):
    pages = [{"items": [item("a", "One", 0)], "nextPageToken": "1"},
             {"items": [item("b", "Two", 1), {**item("c", "Gone", 1), "status": "cancelled"}]}]
    google = FakeGoogle(pages=pages)
    cal = GoogleCalendar(store, google)
    assert cal.sync(now=NOW) == 2
    assert google.gets[1][1]["pageToken"] == "1"
    assert {e.title for e in cal.list(*day_range(0, 2))} == {"One", "Two"}


def test_resync_updates_removes_and_keeps_links(store, mehta):
    cal = GoogleCalendar(store, FakeGoogle([item("a", "Mehta budget call", 0), item("b", "Dentist", 1)]))
    cal.sync(now=NOW)
    cal.link("a", mehta.id)
    cal.session = FakeGoogle([item("a", "Mehta budget call (moved)", 0, hour=11)])
    cal.sync(now=NOW + timedelta(minutes=5))
    entries = cal.list(*day_range(0, 2))
    assert [e.title for e in entries] == ["Mehta budget call (moved)"]
    assert entries[0].event_id == mehta.id
    assert entries[0].start.hour == 11


def test_works_offline_from_last_sync(store):
    cal = GoogleCalendar(store, FakeGoogle([item("a", "Budget call", 0)]))
    cal.sync(now=NOW)
    offline = GoogleCalendar(store, Offline())  # a fresh app start with no network
    out = build_calendar_tools(offline)["list_calendar"].func(start_date=NOW.date().isoformat())
    assert "Budget call" in out and "last synced" in out


def test_not_connected_and_api_errors(store):
    with pytest.raises(CalendarError, match="not connected"):
        GoogleCalendar(store).sync(now=NOW)
    with pytest.raises(CalendarError, match="403"):
        GoogleCalendar(store, FakeGoogle(status_code=403)).sync(now=NOW)


def test_link_filter_and_unlink(store, mehta):
    cal = GoogleCalendar(store, FakeGoogle([item("a", "Call", 0), item("b", "Other", 0, 14)]))
    cal.sync(now=NOW)
    cal.link("a", mehta.id)
    assert [e.google_id for e in cal.list(*day_range(), event_id=mehta.id)] == ["a"]
    cal.link("a", None)
    assert cal.list(*day_range(), event_id=mehta.id) == []
    with pytest.raises(CalendarError):
        cal.link("a", "evt_missing")
    with pytest.raises(CalendarError):
        cal.link("zzz", mehta.id)


def test_suggest_links_by_title_and_date(store, mehta):
    other = store.create_event(Event(title="Nimbus product launch", event_type="corporate",
                                     event_date=NOW.date() + timedelta(days=25)))
    cal = GoogleCalendar(store, FakeGoogle([
        item("a", "Menu tasting for Mehta", 0),
        item("b", "Nimbus launch run of show", 3),
        item("c", "Rehearsal", 11),       # no shared words, but in the week before the wedding
        item("d", "Dentist", 5),          # nothing matches
    ]))
    cal.sync(now=NOW)
    got = {s["google_id"]: s["event_id"] for s in cal.suggest_links()}
    assert got == {"a": mehta.id, "b": other.id}
    cal.link("a", mehta.id)
    assert "a" not in {s["google_id"] for s in cal.suggest_links()}
    assert "c" in {s["google_id"] for s in cal.suggest_links(min_score=0.5)}


def test_create_hold_posts_to_google_and_links(store, mehta):
    google = FakeGoogle()
    cal = GoogleCalendar(store, google)
    start = NOW.replace(hour=15) + timedelta(days=4)
    entry = cal.create_hold("Venue walkthrough", start, start + timedelta(hours=2), mehta.id)
    url, body = google.posts[0]
    assert url.endswith("/calendars/primary/events")
    assert body["summary"] == "Venue walkthrough" and "dateTime" in body["start"]
    assert cal.list(*day_range(4), event_id=mehta.id)[0].google_id == entry.google_id
    with pytest.raises(CalendarError):
        cal.create_hold("Bad", start, start)
    with pytest.raises(CalendarError):
        cal.create_hold("Bad", start, start + timedelta(hours=1), "evt_missing")


def test_tools_have_risk_levels_and_schemas(store, mehta):
    tools = build_calendar_tools(GoogleCalendar(store, FakeGoogle()))
    assert tools["list_calendar"].risk is ToolRisk.READ_ONLY
    assert tools["create_calendar_hold"].risk is ToolRisk.ACTION
    assert tools["list_calendar"].schema is ListCalendarInput
    args = CreateCalendarHoldInput.model_validate(
        {"title": "Walkthrough", "start": "2026-11-27T15:00", "end": "2026-11-27T17:00", "event_id": mehta.id})
    out = json.loads(tools["create_calendar_hold"].func(**args.model_dump()))
    assert out["event_id"] == mehta.id and out["created"] == "new1"
    assert tools["create_calendar_hold"].func(title="x", start="nope", end="nope").startswith("Error")
    assert tools["list_calendar"].func(start_date="31-12-2026").startswith("Error")
    assert "never synced" in tools["list_calendar"].func(start_date=date.today().isoformat())
