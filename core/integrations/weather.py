"""Weather for outdoor events (COP-76, F5), from Open-Meteo (R7: free, no key).

- Only events marked outdoor, with a city in the venue, inside the forecast window.
- Only the city name (then its coordinates and the event date) leaves the laptop, through the
  egress gate as class `public_web` without user data, so every call is logged and strict-local
  mode blocks it.
- `refresh()` is the only function that goes online. The Today page and the agent tool read the
  local cache with `forecasts()`.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from core.privacy import egress
from core.workspace.models import Event, EventStatus
from core.workspace.store import WorkspaceStore

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CREDIT = "Weather data by Open-Meteo.com"
WINDOW_DAYS = 15  # Open-Meteo forecasts 16 days, today included
DAILY = "temperature_2m_max,temperature_2m_min,precipitation_probability_max,wind_speed_10m_max"


class WeatherError(RuntimeError):
    pass


def city_of(venue: Optional[str]) -> Optional[str]:
    """The part of "Venue, City" that may be sent out. A venue without a comma is only used if it
    is a single word: "Sharma farmhouse" must not leave the laptop."""
    parts = [p.strip() for p in (venue or "").split(",") if p.strip()]
    if not parts or (len(parts) == 1 and " " in parts[0]):
        return None
    return parts[-1]


def outdoor_events(store: WorkspaceStore, today: Optional[date] = None) -> List[Event]:
    """Outdoor events that are still on and close enough to have a forecast."""
    today = today or date.today()
    off = (EventStatus.CANCELLED, EventStatus.COMPLETED, EventStatus.DONE)
    return [e for e in store.list_events()
            if e.outdoor and e.status not in off and e.event_date
            and today <= e.event_date <= today + timedelta(days=WINDOW_DAYS)]


def _table(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS weather_cache (
        event_id TEXT PRIMARY KEY REFERENCES events(id) ON DELETE CASCADE,
        city TEXT NOT NULL, event_date TEXT NOT NULL, forecast TEXT NOT NULL, fetched_at TEXT NOT NULL)""")


def _get(url: str, params: Dict[str, Any], summary: str) -> Dict[str, Any]:
    try:
        resp = egress.request("open-meteo", "weather for an outdoor event", summary, url=url, method="GET",
                              params=params, timeout=10, contains_user_data=False)
        resp.raise_for_status()
        return resp.json()
    except egress.EgressError as e:
        raise WeatherError(str(e)) from e
    except (egress.RequestException, ValueError) as e:
        raise WeatherError("Could not reach Open-Meteo. The last saved forecast is still shown.") from e


def fetch_forecast(city: str, day: date) -> Dict[str, Any]:
    places = _get(GEOCODE_URL, {"name": city, "count": 1}, "a city name").get("results")
    if not places:
        raise WeatherError(f"Open-Meteo does not know a place called '{city}'.")
    data = _get(FORECAST_URL, {"latitude": places[0]["latitude"], "longitude": places[0]["longitude"],
                               "daily": DAILY, "timezone": "auto",
                               "start_date": day.isoformat(), "end_date": day.isoformat()},
                "city coordinates and a date")
    try:
        daily = data["daily"]
        return {key: daily[key][0] for key in DAILY.split(",")}
    except (KeyError, IndexError, TypeError) as e:
        raise WeatherError(f"No forecast for {city} on {day.isoformat()}.") from e


def refresh(store: WorkspaceStore, today: Optional[date] = None) -> List[str]:
    """Fetch and cache a forecast for each outdoor event. Returns one message per event skipped."""
    problems = []
    for event in outdoor_events(store, today):
        city = city_of(event.venue)
        if not city:
            problems.append(f"{event.title}: write the venue as 'Venue, City' to get a forecast.")
            continue
        try:
            forecast = fetch_forecast(city, event.event_date)
        except WeatherError as e:
            problems.append(f"{event.title}: {e}")
            continue
        with store._get_connection() as conn:
            _table(conn)
            conn.execute("INSERT OR REPLACE INTO weather_cache VALUES (?, ?, ?, ?, ?)",
                         (event.id, city, event.event_date.isoformat(), json.dumps(forecast),
                          datetime.now().isoformat(timespec="minutes")))
    return problems


def advice(forecast: Dict[str, Any]) -> str:
    rain, hot, wind = (forecast.get(k) for k in
                       ("precipitation_probability_max", "temperature_2m_max", "wind_speed_10m_max"))
    notes = []
    if rain is not None and rain >= 40:
        notes.append("plan rain cover and warn vendors")
    if hot is not None and hot >= 35:
        notes.append("plan shade and water")
    if wind is not None and wind >= 30:
        notes.append("check tents and decor against wind")
    return "; ".join(notes)


def describe(item: Dict[str, Any]) -> str:
    f = item["forecast"]
    text = (f"{item['title']} ({item['city']}, {item['event_date']}): "
            f"{f['temperature_2m_min']:.0f}-{f['temperature_2m_max']:.0f} °C, "
            f"rain {f['precipitation_probability_max'] or 0}%, wind {f['wind_speed_10m_max']:.0f} km/h")
    tip = advice(f)
    return text + (f" → {tip}" if tip else "")


def forecasts(store: WorkspaceStore, event_id: Optional[str] = None,
              today: Optional[date] = None) -> List[Dict[str, Any]]:
    """Cached forecasts for outdoor events. Offline. A cache row for an old city or date is ignored."""
    with store._get_connection() as conn:
        _table(conn)
        rows = {r["event_id"]: dict(r) for r in conn.execute("SELECT * FROM weather_cache")}
    out = []
    for event in outdoor_events(store, today):
        row = rows.get(event.id)
        if (event_id and event.id != event_id) or not row:
            continue
        if row["event_date"] != event.event_date.isoformat() or row["city"] != city_of(event.venue):
            continue
        out.append({**row, "title": event.title, "forecast": json.loads(row["forecast"])})
    return out
