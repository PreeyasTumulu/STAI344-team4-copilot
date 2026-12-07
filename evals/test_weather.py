"""COP-76: weather for outdoor events. requests.get is mocked; no network."""
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

import pytest

from core.integrations import weather
from core.privacy import egress
from core.workspace.models import Event
from core.workspace.store import WorkspaceStore

TODAY = date(2026, 12, 7)
FORECAST = {"temperature_2m_max": [36.2], "temperature_2m_min": [22.0],
            "precipitation_probability_max": [60], "wind_speed_10m_max": [12.0]}


def reply(url, params=None, **_):
    resp = MagicMock()
    resp.json.return_value = ({"results": [{"latitude": 18.6, "longitude": 72.9}]}
                              if url == weather.GEOCODE_URL else {"daily": FORECAST})
    return resp


@pytest.fixture
def store(tmp_path):
    egress.configure(tmp_path)
    store = WorkspaceStore(str(tmp_path / "w.db"))

    def add(eid, venue="Mehta Villa, Alibaug", outdoor=True, days=3):
        store.create_event(Event(id=eid, title=f"Secret client {eid}", venue=venue, outdoor=outdoor,
                                 event_date=TODAY + timedelta(days=days), budget=999999))

    add("evt_out")
    add("evt_indoor", outdoor=False)
    add("evt_far", days=40)
    yield store
    egress.configure()


def test_only_outdoor_events_inside_the_window_are_fetched_and_only_the_city_leaves(store):
    with patch("requests.get", side_effect=reply) as get:
        assert weather.refresh(store, TODAY) == []
    assert get.call_count == 2  # geocode + forecast for the one eligible event
    sent = str([c.args + (c.kwargs["params"],) for c in get.call_args_list])
    assert "Alibaug" in sent
    assert not any(word in sent for word in ("Mehta", "Secret", "999999", "evt_"))
    assert [row["decision"] for row in egress.get_gate().read_log()] == ["allowed", "allowed"]


def test_cache_is_read_offline_and_dropped_when_the_venue_changes(store):
    with patch("requests.get", side_effect=reply):
        weather.refresh(store, TODAY)
    with patch("requests.get", side_effect=AssertionError("network")):
        [item] = weather.forecasts(store, today=TODAY)
        text = weather.describe(item)
        assert "rain 60%" in text and "rain cover" in text and "shade" in text
        store.update_event("evt_out", {"venue": "Lawns, Pune"})
        assert weather.forecasts(store, today=TODAY) == []


def test_strict_local_mode_sends_nothing(store):
    egress.get_gate().set_mode("strict_local")
    with patch("requests.get") as get:
        [problem] = weather.refresh(store, TODAY)
    assert not get.called and "Strict local" in problem


@pytest.mark.parametrize("venue,city", [("Taj West End, Bengaluru", "Bengaluru"), ("Delhi", "Delhi"),
                                        ("Sharma farmhouse", None), ("", None), (None, None)])
def test_city_of(venue, city):
    assert weather.city_of(venue) == city
