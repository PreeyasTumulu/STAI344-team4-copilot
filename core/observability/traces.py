"""Local answer traces (PRD X2, COP-83; decided in R11, docs/research/R11-observability.md).

One row per finished chat run in `traces.db` (data folder, or BICHOLIA_DATA_DIR), with its tool
calls in a second table. The egress gate writes the same id as `trace_id` on every audit line it
logs while the run is active (`current_trace()`), so the Traces page can show what the agent did
and what left the laptop side by side.

Stored: the question cut to 200 characters, model, timings, tokens, tool names and arguments.
Not stored: answers, prompts and tool output (it can hold contract text).
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

ROOT = Path(__file__).resolve().parents[2]
DB_FILE = "traces.db"
MAX_TRACES = 500
QUERY_CHARS = 200

# Connector labels used by the filters on the Traces page.
CONNECTORS = ("Local model", "Cloud model", "Google Calendar", "Gmail", "Weather")
_CLOUD_PROVIDERS = {"groq", "openrouter"}
_CALENDAR_TOOLS_PREFIX = ("calendar", "create_calendar_hold", "list_calendar")
_GMAIL_TOOLS_PREFIX = ("inbox", "gmail")

_current: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("bicholia_trace_id", default=None)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS traces (
    id TEXT PRIMARY KEY, ts TEXT NOT NULL, query TEXT, event_id TEXT, model TEXT, provider TEXT,
    status TEXT NOT NULL, ttft_ms REAL, latency_ms REAL, prompt_tokens INTEGER,
    completion_tokens INTEGER, steps INTEGER, fallbacks TEXT, egress TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS tool_calls (
    trace_id TEXT NOT NULL REFERENCES traces(id) ON DELETE CASCADE, seq INTEGER NOT NULL,
    tool_name TEXT NOT NULL, args TEXT, error INTEGER NOT NULL, declined INTEGER NOT NULL,
    duration_ms REAL, PRIMARY KEY (trace_id, seq)
);
CREATE INDEX IF NOT EXISTS traces_ts ON traces(ts);
"""


def current_trace() -> Optional[str]:
    """The trace id of the chat run in progress, or None outside a run."""
    return _current.get()


@contextlib.contextmanager
def tracing(trace_id: str) -> Iterator[None]:
    token = _current.set(trace_id)
    try:
        yield
    finally:
        _current.reset(token)


def _default_path() -> Path:
    return Path(os.environ.get("BICHOLIA_DATA_DIR") or ROOT / "data") / DB_FILE


def connector_of_destination(destination: Optional[str], purpose: str = "") -> Optional[str]:
    """Map an egress log line to a connector label (None for the local model)."""
    dest = (destination or "").lower()
    if dest in _CLOUD_PROVIDERS:
        return "Cloud model"
    if dest == "google":
        return "Gmail" if "mail" in purpose.lower() or "inbox" in purpose.lower() else "Google Calendar"
    if dest in {"open-meteo", "weather"}:
        return "Weather"
    if dest == "ollama":
        return "Local model"
    return None


def connectors_of_trace(trace: Dict[str, Any]) -> List[str]:
    """Every connector a trace used: its model, plus Calendar/Gmail/Weather from its tools."""
    found = ["Cloud model" if (trace.get("provider") or "").lower() in _CLOUD_PROVIDERS else "Local model"]
    for call in trace.get("tool_calls", []):
        name = call["tool_name"]
        if name.startswith(_CALENDAR_TOOLS_PREFIX):
            found.append("Google Calendar")
        elif name.startswith(_GMAIL_TOOLS_PREFIX):
            found.append("Gmail")
        elif "weather" in name:
            found.append("Weather")
    return list(dict.fromkeys(found))


def event_of_state(state: Dict[str, Any]) -> Optional[str]:
    """The active event, else the first event_id the tools were called with."""
    if state.get("active_event_id"):
        return state["active_event_id"]
    for result in state.get("tool_results") or []:
        event_id = (result.get("args") or {}).get("event_id")
        if event_id:
            return event_id
    return None


class TraceStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else _default_path()
        self._lock = threading.Lock()

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted rows, or the file keeps their text (COP-110)
        conn.executescript(_SCHEMA)
        return conn

    def record(self, state: Dict[str, Any]) -> str:
        """Store one finished graph run (the dict CopilotGraph returns). Returns the trace id."""
        metrics = state.get("metrics") or {}
        egress_decision = metrics.get("egress")
        status = "kept_local" if egress_decision == "kept_local" else "error" if state.get("error") else "answered"
        trace_id = state["thread_id"]
        row = (
            trace_id, datetime.now().astimezone().isoformat(timespec="seconds"),
            (state.get("query") or "")[:QUERY_CHARS], event_of_state(state),
            metrics.get("model"), metrics.get("provider"), status,
            metrics.get("ttft_ms"), round(metrics.get("latency_ms") or 0.0, 2),
            metrics.get("prompt_tokens"), metrics.get("completion_tokens"),
            metrics.get("steps_taken", state.get("step_count")),
            json.dumps(metrics.get("fallbacks") or []), egress_decision, state.get("error"),
        )
        calls = [
            (trace_id, i, r["tool_name"], json.dumps(r.get("args") or {}, default=str),
             int(bool(r.get("error"))), int(bool(r.get("declined"))), r.get("duration_ms"))
            for i, r in enumerate(state.get("tool_results") or [])
        ]
        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            conn.execute("INSERT OR REPLACE INTO traces VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", row)
            conn.execute("DELETE FROM tool_calls WHERE trace_id = ?", (trace_id,))
            conn.executemany("INSERT INTO tool_calls VALUES (?,?,?,?,?,?,?)", calls)
            conn.execute(
                "DELETE FROM traces WHERE id NOT IN (SELECT id FROM traces ORDER BY ts DESC, rowid DESC LIMIT ?)",
                (MAX_TRACES,),
            )
        return trace_id

    def recent(self, limit: int = 50, event_id: Optional[str] = None,
               connector: Optional[str] = None) -> List[Dict[str, Any]]:
        """Newest first, each with its `tool_calls` and `connectors`. Filters are optional."""
        if not self.path.exists():
            return []
        sql, params = "SELECT * FROM traces", []
        if event_id:
            sql, params = sql + " WHERE event_id = ?", [event_id]
        sql += " ORDER BY ts DESC, rowid DESC"
        with contextlib.closing(self._connect()) as conn:
            traces = [dict(r) for r in conn.execute(sql, params)]
            for t in traces:
                t["fallbacks"] = json.loads(t["fallbacks"] or "[]")
                t["tool_calls"] = [
                    {**dict(c), "args": json.loads(c["args"] or "{}")}
                    for c in conn.execute("SELECT * FROM tool_calls WHERE trace_id = ? ORDER BY seq", (t["id"],))
                ]
                t["connectors"] = connectors_of_trace(t)
        if connector:
            traces = [t for t in traces if connector in t["connectors"]]
        return traces[:limit]

    def forget_text_before(self, cutoff: datetime) -> int:
        """Clear the question text and tool arguments of traces older than `cutoff` (COP-97). The
        numbers (latency, tokens, model, status) stay for the Traces page. Returns how many."""
        if not self.path.exists():
            return 0
        when = cutoff.astimezone().isoformat(timespec="seconds")
        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            ids = [r[0] for r in conn.execute(
                "SELECT id FROM traces WHERE ts < ? AND (query IS NOT NULL OR id IN "
                "(SELECT trace_id FROM tool_calls WHERE args IS NOT NULL))", (when,))]
            conn.executemany("UPDATE traces SET query = NULL WHERE id = ?", [(i,) for i in ids])
            conn.executemany("UPDATE tool_calls SET args = NULL WHERE trace_id = ?", [(i,) for i in ids])
        return len(ids)

    def forget_event(self, event_id: str) -> int:
        """Clear everything in an erased event's traces that can name someone (COP-110): question,
        tool arguments, error text and the event ID itself, which is made from the title. The
        numbers stay. Traces asked without an event are not found; they age out (`forget_text_before`)."""
        if not self.path.exists():
            return 0
        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            conn.execute("UPDATE tool_calls SET args = NULL WHERE trace_id IN "
                         "(SELECT id FROM traces WHERE event_id = ?)", (event_id,))
            return conn.execute("UPDATE traces SET query = NULL, error = NULL, event_id = NULL WHERE event_id = ?",
                                (event_id,)).rowcount

    def clear(self) -> None:
        if self.path.exists():
            with self._lock, contextlib.closing(self._connect()) as conn, conn:
                conn.execute("DELETE FROM tool_calls")
                conn.execute("DELETE FROM traces")


_store: Optional[TraceStore] = None


def get_store() -> TraceStore:
    """The process-wide store. Re-created when BICHOLIA_DATA_DIR points somewhere else."""
    global _store
    if _store is None or _store.path != _default_path():
        _store = TraceStore()
    return _store
