"""Retention and auto-delete (COP-97, DPDP s8(7) and s8(8)).

Once an event is over, its personal data has served its purpose. N days after the event date
(default 90), the clean-up erases the event: its tasks, assignments, payments, notes, timeline,
weather cache and document chunks, and its client if no other event uses them. Files are deleted
only inside the data folder: the Documents page indexes PDFs where they are, so originals in the
planner's own folders are left alone (Settings says so).
It also clears the question text of traces older than N days, and drops egress-log lines older
than one year (the DPDP Rules ask for one year of logs for investigations, so not N days).

"Never" is allowed but warned against in Settings. Cancelled events without a date are left
alone: there is no end date to count from.

The clean-up runs when the app starts (`run_on_startup`, once per process) and can be run by
hand from Settings. Every run that removes something appends one line to `retention_log.jsonl`
with counts only. No event ID, title or name goes in the log, because IDs are made from titles
(`evt_mehta_wedding`).

Files (git-ignored, in the data folder, `BICHOLIA_DATA_DIR` overrides it):
- `retention.json`:       {"days": 90} or {"days": null} for never
- `retention_log.jsonl`:  {"ts": ..., "retention_days": 90, "events_erased": 2, "rows_erased": 31, ...}
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
SETTINGS_FILE = "retention.json"
LOG_FILE = "retention_log.jsonl"
DEFAULT_DAYS = 90
CHOICES = [30, 90, 180, 365, None]  # None = never; Settings shows a warning for it
EGRESS_LOG_DAYS = 365  # DPDP Rules: keep logs of processing for at least one year

_started = False
_start_lock = threading.Lock()


def _data_dir(data_dir: Optional[Path] = None) -> Path:
    return Path(data_dir) if data_dir else Path(os.environ.get("BICHOLIA_DATA_DIR") or ROOT / "data")


# ---------------------------------------------------------------------- the setting


def get_days(data_dir: Optional[Path] = None) -> Optional[int]:
    """Days after the event to keep its data; None means never delete."""
    try:
        data = json.loads((_data_dir(data_dir) / SETTINGS_FILE).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return DEFAULT_DAYS
    days = data.get("days", DEFAULT_DAYS)
    return None if days is None else max(1, int(days))


def set_days(days: Optional[int], data_dir: Optional[Path] = None) -> None:
    if days is not None and int(days) < 1:
        raise ValueError("Retention must be at least 1 day, or None for never.")
    folder = _data_dir(data_dir)
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / (SETTINGS_FILE + ".tmp")
    tmp.write_text(json.dumps({"days": None if days is None else int(days)}), encoding="utf-8")
    tmp.replace(folder / SETTINGS_FILE)


# ---------------------------------------------------------------------- the clean-up


def due_events(events: List[Any], days: int, today: date) -> List[Any]:
    """Events whose date is more than `days` days ago."""
    cutoff = today - timedelta(days=days)
    return [e for e in events if e.event_date and e.event_date < cutoff]


def run_cleanup(
    store: Any = None,
    vectors: Any = None,
    traces_store: Any = None,
    data_dir: Optional[Path] = None,
    now: Optional[Callable[[], datetime]] = None,
) -> Dict[str, Any]:
    """Apply the retention setting once. Returns what was removed (counts only). `now` is for tests
    (a fake clock); the stores default to the ones the app uses."""
    clock = now or (lambda: datetime.now().astimezone())
    current = clock()
    folder = _data_dir(data_dir)
    days = get_days(folder)
    report: Dict[str, Any] = {"ts": current.isoformat(timespec="seconds"), "retention_days": days,
                              "events_erased": 0, "rows_erased": 0, "documents_erased": 0,
                              "trace_texts_cleared": 0, "egress_lines_dropped": 0}

    if traces_store is None:
        from core.observability import traces
        traces_store = traces.get_store()

    erased: List[str] = []
    if days is not None:
        if store is None:
            from core.workspace.store import WorkspaceStore
            store = WorkspaceStore()
        if vectors is None:
            from core.rag.store import VectorStore
            vectors = VectorStore()
        for event in due_events(store.list_events(), days, current.date()):
            paths = vectors.file_paths(event.id)
            report["documents_erased"] += vectors.delete_event(event.id)
            for path in paths:
                _remove_file(path, folder)
            traces_store.forget_event(event.id)
            erased.append(event.id)
            counts = store.erase_event(event.id)
            report["events_erased"] += 1
            report["rows_erased"] += sum(counts.values())

        report["trace_texts_cleared"] = traces_store.forget_text_before(current - timedelta(days=days))

    # Egress-log lines are kept one year whatever the setting, and dropped after that even on "never".
    report["egress_lines_dropped"] = _trim_egress_log(folder, current - timedelta(days=EGRESS_LOG_DAYS), erased)

    removed = sum(report[k] for k in ("events_erased", "documents_erased", "trace_texts_cleared",
                                      "egress_lines_dropped"))
    if removed:
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / LOG_FILE).open("a", encoding="utf-8") as f:
            f.write(json.dumps(report) + "\n")
    return report


def _remove_file(path: str, folder: Path) -> None:
    """Delete an event's document, but only inside the data folder. Anything else is an original
    the planner (or git) owns."""
    try:
        target = Path(path).resolve()
        if folder.resolve() in target.parents:
            target.unlink(missing_ok=True)
    except OSError as e:
        log.warning("Could not delete an uploaded document: %s", type(e).__name__)


def _trim_egress_log(folder: Path, cutoff: datetime, erased: Sequence[str] = ()) -> int:
    """Drop lines older than `cutoff`. Lines of erased events stay (one-year rule) without their
    event ID, which is made from the title and can hold a name (COP-110)."""
    from core.privacy import egress

    path = folder / "egress_log.jsonl"
    with egress.get_gate()._lock:  # held from read to replace, so no line written in between is lost
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return 0
        keep, changed = [], False
        for line in lines:
            try:
                entry = json.loads(line)
                ts = datetime.fromisoformat(entry["ts"])
                if erased and entry.get("event_id") in erased:
                    line, changed = json.dumps({**entry, "event_id": None}), True
            except (ValueError, KeyError, TypeError):
                keep.append(line)  # never drop a line we can't read
                continue
            if ts.tzinfo is None:
                ts = ts.astimezone()
            if ts >= cutoff:
                keep.append(line)
        dropped = len(lines) - len(keep)
        if dropped or changed:
            tmp = path.with_suffix(".tmp")
            tmp.write_text("".join(l + "\n" for l in keep), encoding="utf-8")
            tmp.replace(path)
    return dropped


def read_log(data_dir: Optional[Path] = None, limit: Optional[int] = None) -> List[Dict[str, Any]]:
    try:
        lines = (_data_dir(data_dir) / LOG_FILE).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    rows = [json.loads(l) for l in lines if l.strip()]
    return rows[-limit:] if limit else rows


def run_on_startup() -> Optional[Dict[str, Any]]:
    """Run the clean-up once per process (Streamlit reruns the script on every click). Never
    raises: a failed clean-up is logged and tried again next start."""
    global _started
    with _start_lock:
        if _started:
            return None
        _started = True
    try:
        return run_cleanup()
    except Exception as e:
        log.warning("Retention clean-up failed: %s", e)
        return None
