"""Data principal (person) and event export & erasure for DPDP compliance (COP-101).

Provides:
- export_person(person_id, ..., fmt="dict"|"json"|"csv")
- export_event(event_id, ..., fmt="dict"|"json"|"csv")
- erase_person(person_id, ...)
- erase_event(event_id, ...)
- Hook registry (SubjectHook / register_hook / clear_hooks) for external stores (e.g. Gmail/Calendar).

All SQLite deletions run with PRAGMA secure_delete = ON followed by VACUUM so deleted rows leave
no recoverable raw bytes on disk, and erasure_log.jsonl records metadata counts only (no PII).
"""
from __future__ import annotations

import contextlib
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Protocol, Sequence

from core.observability.traces import TraceStore
from core.rag.store import VectorStore
from core.workspace.models import Person
from core.workspace.store import WorkspaceStore

REDACTED_MARKER = "[erased]"


class SubjectHook(Protocol):
    """Extension interface for external stores (e.g. Gmail, Google Calendar)."""

    name: str

    def export_person(self, person: Person) -> Dict[str, Any]:
        ...

    def export_event(self, event_id: str) -> Dict[str, Any]:
        ...

    def erase_person(self, person: Person) -> Dict[str, Any]:
        ...

    def erase_event(self, event_id: str) -> Dict[str, Any]:
        ...


_HOOKS: List[Any] = []


def register_hook(hook: Any) -> None:
    """Register an extension hook for export/erasure (idempotent by name)."""
    hook_name = getattr(hook, "name", repr(hook))
    unregister_hook(hook_name)
    _HOOKS.append(hook)


def unregister_hook(name: str) -> None:
    """Remove a registered hook by its `.name` attribute."""
    global _HOOKS
    _HOOKS = [h for h in _HOOKS if getattr(h, "name", repr(h)) != name]


def clear_hooks() -> None:
    """Clear all registered hooks (primarily for tests)."""
    _HOOKS.clear()


def list_hooks() -> List[Any]:
    return list(_HOOKS)


# ---------------------------------------------------------------- helpers

def _resolve_data_dir(
    store: Optional[WorkspaceStore],
    data_dir: Optional[Path | str],
) -> Path:
    if data_dir is not None:
        return Path(data_dir)
    if store is not None:
        return Path(store.db_path).resolve().parent
    env_dir = os.environ.get("BICHOLIA_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    return Path(__file__).resolve().parents[2] / "data"


def _resolve_stores(
    store: Optional[WorkspaceStore] = None,
    vectors: Optional[VectorStore] = None,
    traces_store: Optional[TraceStore] = None,
    data_dir: Optional[Path | str] = None,
) -> tuple[WorkspaceStore, Optional[VectorStore], Optional[TraceStore], Path]:
    resolved_dir = _resolve_data_dir(store, data_dir)
    ws = store or WorkspaceStore(str(resolved_dir / "bicholia.db"))

    if vectors is None:
        vs_path = resolved_dir / "vector_store.db"
        if vs_path.exists():
            vectors = VectorStore(str(vs_path))

    if traces_store is None:
        tr_path = resolved_dir / "traces.db"
        if tr_path.exists():
            traces_store = TraceStore(tr_path)

    return ws, vectors, traces_store, resolved_dir


def _build_marker_regex(markers: Sequence[str]) -> Optional[re.Pattern[str]]:
    cleaned = sorted({m.strip() for m in markers if m and len(m.strip()) >= 3}, key=len, reverse=True)
    if not cleaned:
        return None
    pattern = "|".join(re.escape(m) for m in cleaned)
    # Whole words only, so erasing "Ann Lee" leaves "Joann Leeds" alone.
    return re.compile(rf"(?<![^\W_])(?:{pattern})(?![^\W_])", re.IGNORECASE)


def _scrub_text(value: Optional[str], pattern: Optional[re.Pattern[str]]) -> tuple[Optional[str], bool]:
    if not value or not pattern:
        return value, False
    new_val, count = pattern.subn(REDACTED_MARKER, value)
    return new_val, count > 0


def _remove_uploads(files: Iterable[Path], data_dir: Path) -> int:
    """Delete uploaded copies inside the data folder. A file anywhere else is the planner's own
    original (an erased document is forgotten, but that file stays). Returns how many were deleted."""
    removed = 0
    for path in files:
        if data_dir.resolve() in path.resolve().parents and path.is_file():
            path.unlink()
            removed += 1
    return removed


def _vacuum_sqlite(db_path: Path | str) -> None:
    path = Path(db_path)
    if not path.exists():
        return
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("PRAGMA secure_delete = ON")
        conn.execute("VACUUM")
        conn.commit()
    finally:
        conn.close()


def _append_erasure_log(
    data_dir: Path,
    scope: str,
    target_id: str,
    counts: Dict[str, int],
) -> None:
    """Write a metadata-only erasure audit entry (never contains PII or readable IDs)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    target_hash = hashlib.sha256(target_id.encode("utf-8")).hexdigest()[:16]
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "scope": scope,
        "target_hash": target_hash,
        "status": "erased",
        "counts": counts,
    }
    log_path = data_dir / "erasure_log.jsonl"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def _row_matches_markers(text: Optional[str], pattern: Optional[re.Pattern[str]]) -> bool:
    return bool(text and pattern and pattern.search(text))


def _person_markers(person: Person) -> List[str]:
    """What identifies this person anywhere. A first name alone does not: see _first_name_pattern."""
    markers = [person.id, person.name, person.email, person.phone]
    return [m for m in markers if m and len(m.strip()) >= 3]


def _first_name_pattern(ws: WorkspaceStore, person: Person) -> Optional[re.Pattern[str]]:
    """The first name alone, to be matched only in the rows of the person's own event. None when
    someone else on that event has the same first name, so their data is never taken for this person's."""
    words = (person.name or "").split()
    if not person.event_id or not words or len(words[0]) < 4:
        return None
    first = words[0]
    others = [p.name for p in ws.list_people(event_id=person.event_id) if p.id != person.id]
    event = ws.get_event(person.event_id)
    client = ws.get_client(event.client_id) if event and event.client_id else None
    if client and client.name != person.name:
        others.append(client.name)
    pattern = _build_marker_regex([first])
    return None if any(pattern.search(name) for name in others) else pattern


def _serialize_model(obj: Any) -> Dict[str, Any]:
    if hasattr(obj, "model_dump"):
        return obj.model_dump(mode="json")
    if isinstance(obj, dict):
        return obj
    return dict(obj)


def bundle_to_csv(bundle: Dict[str, Any]) -> str:
    """Serialize an export_person or export_event bundle dict into flat audit-ready CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["section", "record_id", "field", "value"])

    def _emit_dict(section: str, record_id: str, data: Dict[str, Any]) -> None:
        for k, v in data.items():
            if isinstance(v, (dict, list)):
                val_str = json.dumps(v, default=str)
            else:
                val_str = "" if v is None else str(v)
            writer.writerow([section, record_id, k, val_str])

    for key, val in bundle.items():
        if isinstance(val, dict):
            if "id" in val:
                _emit_dict(key, str(val["id"]), val)
            else:
                for sub_k, sub_v in val.items():
                    if isinstance(sub_v, list):
                        for idx, item in enumerate(sub_v):
                            if isinstance(item, dict):
                                _emit_dict(f"{key}.{sub_k}", str(item.get("id", idx)), item)
                            else:
                                writer.writerow([f"{key}.{sub_k}", str(idx), "value", str(item)])
                    elif isinstance(sub_v, dict):
                        _emit_dict(f"{key}.{sub_k}", str(sub_v.get("id", sub_k)), sub_v)
                    else:
                        writer.writerow([key, "", sub_k, "" if sub_v is None else str(sub_v)])
        elif isinstance(val, list):
            for idx, item in enumerate(val):
                if isinstance(item, dict):
                    rec_id = str(item.get("id") or item.get("chunk_id") or item.get("filename") or idx)
                    _emit_dict(key, rec_id, item)
                else:
                    writer.writerow([key, str(idx), "value", str(item)])
        else:
            writer.writerow(["metadata", "", key, "" if val is None else str(val)])

    return buf.getvalue()


def _format_export(bundle: Dict[str, Any], fmt: str) -> Any:
    fmt_norm = (fmt or "dict").lower()
    if fmt_norm == "dict":
        return bundle
    if fmt_norm == "json":
        return json.dumps(bundle, indent=2, default=str)
    if fmt_norm == "csv":
        return bundle_to_csv(bundle)
    raise ValueError(f"Unsupported export format '{fmt}'. Expected 'dict', 'json', or 'csv'.")


# ---------------------------------------------------------------- exports

def export_person(
    person_id: str,
    *,
    store: Optional[WorkspaceStore] = None,
    vectors: Optional[VectorStore] = None,
    traces_store: Optional[TraceStore] = None,
    data_dir: Optional[Path | str] = None,
    fmt: str = "dict",
) -> Any:
    """Export all local records associated with a registered person (JSON/CSV/dict)."""
    ws, vs, ts, _ = _resolve_stores(store, vectors, traces_store, data_dir)
    person = ws.get_person(person_id)
    if not person:
        raise ValueError(f"Person '{person_id}' not found.")

    pattern = _build_marker_regex(_person_markers(person))
    first = _first_name_pattern(ws, person)

    def mentions(row: Any, *cols: str) -> bool:
        own = first if row["event_id"] == person.event_id else None
        return any(_row_matches_markers(row[c], pattern) or _row_matches_markers(row[c], own) for c in cols)

    with ws._get_connection() as conn:
        clients = [
            dict(r)
            for r in conn.execute("SELECT * FROM clients").fetchall()
            if (person.email and r["email"] == person.email)
            or (person.phone and r["phone"] == person.phone)
            or _row_matches_markers(r["name"], pattern)
            or _row_matches_markers(r["notes"], pattern)
        ]
        event_rows = (
            [dict(r) for r in conn.execute("SELECT * FROM events WHERE id = ?", (person.event_id,)).fetchall()]
            if person.event_id
            else []
        )
        notes = [
            dict(r)
            for r in conn.execute("SELECT * FROM notes").fetchall()
            if mentions(r, "content")
        ]
        tasks = [
            dict(r)
            for r in conn.execute("SELECT * FROM tasks").fetchall()
            if mentions(r, "title", "owner", "notes")
        ]
        payments = [
            dict(r)
            for r in conn.execute("SELECT * FROM payments").fetchall()
            if mentions(r, "notes")
        ]
        timeline_items = [
            dict(r)
            for r in conn.execute("SELECT * FROM timeline_items").fetchall()
            if mentions(r, "title", "notes")
        ]

    doc_chunks: List[Dict[str, Any]] = []
    if vs is not None:
        with vs._get_connection() as conn:
            for r in conn.execute(
                "SELECT chunk_id, filename, page, chunk_index, text, raw_text, event_id, vendor_id FROM document_chunks"
            ).fetchall():
                if mentions(r, "filename", "text", "raw_text"):
                    doc_chunks.append(dict(r))

    traces: List[Dict[str, Any]] = []
    if ts is not None and ts.path.exists():
        for t in ts.recent(limit=500):
            haystack = json.dumps(t, default=str)
            own = first if t.get("event_id") == person.event_id else None
            if _row_matches_markers(haystack, pattern) or _row_matches_markers(haystack, own):
                traces.append(t)

    hook_data: Dict[str, Any] = {}
    for hook in _HOOKS:
        if hasattr(hook, "export_person"):
            hook_name = getattr(hook, "name", hook.__class__.__name__)
            hook_data[hook_name] = hook.export_person(person)

    bundle = {
        "scope": "person",
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "person": _serialize_model(person),
        "clients": clients,
        "events": event_rows,
        "notes": notes,
        "tasks": tasks,
        "payments": payments,
        "timeline_items": timeline_items,
        "document_chunks": doc_chunks,
        "traces": traces,
        "hooks": hook_data,
    }
    return _format_export(bundle, fmt)


def export_event(
    event_id: str,
    *,
    store: Optional[WorkspaceStore] = None,
    vectors: Optional[VectorStore] = None,
    traces_store: Optional[TraceStore] = None,
    data_dir: Optional[Path | str] = None,
    fmt: str = "dict",
) -> Any:
    """Export all local records for an event (JSON/CSV/dict)."""
    ws, vs, ts, _ = _resolve_stores(store, vectors, traces_store, data_dir)
    event = ws.get_event(event_id)
    if not event:
        raise ValueError(f"Event '{event_id}' not found.")

    client = ws.get_client(event.client_id) if event.client_id else None
    people = [_serialize_model(p) for p in ws.list_people(event_id=event_id, include_withdrawn=True)]
    assignments = [_serialize_model(a) for a in ws.list_assignments(event_id)]
    tasks = [_serialize_model(t) for t in ws.list_tasks(event_id)]
    payments = [_serialize_model(p) for p in ws.list_payments(event_id)]
    notes = [_serialize_model(n) for n in ws.list_notes(event_id)]
    timeline_items = [_serialize_model(t) for t in ws.list_timeline_items(event_id)]

    doc_files: List[Dict[str, Any]] = []
    doc_chunks: List[Dict[str, Any]] = []
    if vs is not None:
        with vs._get_connection() as conn:
            doc_files = [
                dict(r)
                for r in conn.execute("SELECT * FROM document_files WHERE event_id = ?", (event_id,)).fetchall()
            ]
            doc_chunks = [
                dict(r)
                for r in conn.execute(
                    "SELECT chunk_id, filename, page, chunk_index, text, raw_text, event_id, vendor_id "
                    "FROM document_chunks WHERE event_id = ?",
                    (event_id,),
                ).fetchall()
            ]

    traces = ts.recent(limit=500, event_id=event_id) if (ts is not None and ts.path.exists()) else []

    hook_data: Dict[str, Any] = {}
    for hook in _HOOKS:
        if hasattr(hook, "export_event"):
            hook_name = getattr(hook, "name", hook.__class__.__name__)
            hook_data[hook_name] = hook.export_event(event_id)

    bundle = {
        "scope": "event",
        "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "event": _serialize_model(event),
        "client": _serialize_model(client) if client else None,
        "people": people,
        "assignments": assignments,
        "tasks": tasks,
        "payments": payments,
        "notes": notes,
        "timeline_items": timeline_items,
        "document_files": doc_files,
        "document_chunks": doc_chunks,
        "traces": traces,
        "hooks": hook_data,
    }
    return _format_export(bundle, fmt)


# ---------------------------------------------------------------- erasures

def _scrub_egress_log(data_dir: Path, *, event_id: Optional[str] = None, pattern: Optional[re.Pattern[str]] = None,
                      own_event: Optional[str] = None, first: Optional[re.Pattern[str]] = None) -> int:
    log_path = data_dir / "egress_log.jsonl"
    if not log_path.exists():
        return 0
    changed = 0
    out_lines: List[str] = []
    for raw in log_path.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            scrubbed, hit = _scrub_text(raw, pattern)
            if hit:
                changed += 1
            out_lines.append(scrubbed or "")
            continue
        line_changed = False
        if first and obj.get("event_id") in (None, own_event):
            for k, v in list(obj.items()):
                if isinstance(v, str) and first.search(v):
                    obj[k] = first.sub(REDACTED_MARKER, v)
                    line_changed = True
        if event_id and obj.get("event_id") == event_id:
            obj["event_id"] = None
            line_changed = True
        if pattern:
            for k, v in list(obj.items()):
                if isinstance(v, str) and pattern.search(v):
                    obj[k] = pattern.sub(REDACTED_MARKER, v)
                    line_changed = True
        if line_changed:
            changed += 1
        out_lines.append(json.dumps(obj))
    log_path.write_text(("\n".join(out_lines) + "\n") if out_lines else "", encoding="utf-8")
    return changed


def erase_person(
    person_id: str,
    *,
    store: Optional[WorkspaceStore] = None,
    vectors: Optional[VectorStore] = None,
    traces_store: Optional[TraceStore] = None,
    data_dir: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Erase a person across SQLite, vectors, traces, uploaded docs, and registered hooks."""
    ws, vs, ts, resolved_dir = _resolve_stores(store, vectors, traces_store, data_dir)
    person = ws.get_person(person_id)
    if not person:
        return {"erased": False, "person_id": person_id, "reason": "not_found"}

    pattern = _build_marker_regex(_person_markers(person))
    first = _first_name_pattern(ws, person)  # read before the person's row is deleted
    counts: Dict[str, int] = {
        "people": 0,
        "clients": 0,
        "shared_rows_scrubbed": 0,
        "vector_chunks": 0,
        "files_removed": 0,
        "traces_scrubbed": 0,
        "egress_lines_scrubbed": 0,
    }

    with ws._get_connection() as conn:
        counts["people"] = conn.execute("DELETE FROM people WHERE id = ?", (person_id,)).rowcount

        # Delete unreferenced/exclusively owned client records, else anonymize shared client row
        for cli in conn.execute("SELECT * FROM clients").fetchall():
            matches_client = (
                (person.email and cli["email"] == person.email)
                or (person.phone and cli["phone"] == person.phone)
                or _row_matches_markers(cli["name"], pattern)
            )
            if not matches_client:
                continue
            ref_events = conn.execute(
                "SELECT COUNT(*) FROM events WHERE client_id = ?", (cli["id"],)
            ).fetchone()[0]
            if ref_events == 0:
                counts["clients"] += conn.execute("DELETE FROM clients WHERE id = ?", (cli["id"],)).rowcount
            else:
                new_notes, _ = _scrub_text(cli["notes"], pattern)
                conn.execute(
                    "UPDATE clients SET name = ?, email = NULL, phone = NULL, notes = ? WHERE id = ?",
                    (REDACTED_MARKER, new_notes, cli["id"]),
                )
                counts["clients"] += 1

        # Anonymize personal references inside shared operational tables
        text_targets = [
            ("notes", ["content", "author"]),
            ("tasks", ["title", "owner", "notes"]),
            ("payments", ["notes"]),
            ("assignments", ["notes"]),
            ("timeline_items", ["title", "notes"]),
            ("events", ["title", "venue", "notes"]),
            ("vendors", ["contact_name", "notes"]),
        ]
        for table, cols in text_targets:
            event_col = {"events": "id", "vendors": "NULL"}.get(table, "event_id")
            for row in conn.execute(f"SELECT id, {event_col} AS event_id, {', '.join(cols)} FROM {table}").fetchall():
                own_event = person.event_id is not None and row["event_id"] == person.event_id
                updates: Dict[str, Any] = {}
                for col in cols:
                    scrubbed, hit = _scrub_text(row[col], pattern)
                    if own_event:
                        scrubbed, first_hit = _scrub_text(scrubbed, first)
                        hit = hit or first_hit
                    if hit:
                        updates[col] = scrubbed
                if updates:
                    set_sql = ", ".join(f"{c} = ?" for c in updates)
                    conn.execute(
                        f"UPDATE {table} SET {set_sql} WHERE id = ?",
                        list(updates.values()) + [row["id"]],
                    )
                    counts["shared_rows_scrubbed"] += 1

        # Also clean guardian_contact/notes on other minor rows referencing deleted email/phone
        if person.email or person.phone:
            for row in conn.execute("SELECT id, guardian_contact FROM people WHERE guardian_id = ?", (person_id,)).fetchall():
                conn.execute(
                    "UPDATE people SET guardian_id = NULL, guardian_name = ?, guardian_contact = NULL WHERE id = ?",
                    (REDACTED_MARKER, row["id"]),
                )

    _vacuum_sqlite(ws.db_path)

    if vs is not None:
        files_to_remove: List[Path] = []
        with vs._get_connection() as conn:
            conn.execute("PRAGMA secure_delete = ON")
            for ch in conn.execute("SELECT chunk_id, filename, text, raw_text, event_id FROM document_chunks").fetchall():
                own = first if person.event_id is not None and ch["event_id"] == person.event_id else None
                if any(_row_matches_markers(ch[c], p) for c in ("filename", "text", "raw_text") for p in (pattern, own)):
                    counts["vector_chunks"] += conn.execute(
                        "DELETE FROM document_chunks WHERE chunk_id = ?", (ch["chunk_id"],)
                    ).rowcount

            for df in conn.execute("SELECT filename, file_path FROM document_files").fetchall():
                rem = conn.execute(
                    "SELECT COUNT(*) FROM document_chunks WHERE filename = ?", (df["filename"],)
                ).fetchone()[0]
                if rem == 0 or _row_matches_markers(df["filename"], pattern):
                    conn.execute("DELETE FROM document_chunks WHERE filename = ?", (df["filename"],))
                    conn.execute("DELETE FROM document_files WHERE filename = ?", (df["filename"],))
                    if df["file_path"]:
                        files_to_remove.append(Path(df["file_path"]))
                else:
                    conn.execute(
                        "UPDATE document_files SET chunk_count = ? WHERE filename = ?", (rem, df["filename"])
                    )
        _vacuum_sqlite(vs.db_path)
        counts["files_removed"] += _remove_uploads(files_to_remove, resolved_dir)

    if ts is not None and ts.path.exists():
        with contextlib.closing(ts._connect()) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA secure_delete = ON")
            for tr in conn.execute("SELECT id, event_id, query, error FROM traces").fetchall():
                q_new, q_hit = _scrub_text(tr["query"], pattern)
                e_new, e_hit = _scrub_text(tr["error"], pattern)
                if person.event_id is not None and tr["event_id"] == person.event_id:
                    q_new, q_first = _scrub_text(q_new, first)
                    e_new, e_first = _scrub_text(e_new, first)
                    q_hit, e_hit = q_hit or q_first, e_hit or e_first
                if q_hit or e_hit:
                    conn.execute("UPDATE traces SET query = ?, error = ? WHERE id = ?", (q_new, e_new, tr["id"]))
                    counts["traces_scrubbed"] += 1
            for tc in conn.execute("SELECT trace_id, seq, args FROM tool_calls").fetchall():
                a_new, a_hit = _scrub_text(tc["args"], pattern)
                if a_hit:
                    conn.execute(
                        "UPDATE tool_calls SET args = ? WHERE trace_id = ? AND seq = ?",
                        (a_new, tc["trace_id"], tc["seq"]),
                    )
                    counts["traces_scrubbed"] += 1
        _vacuum_sqlite(ts.path)

    counts["egress_lines_scrubbed"] = _scrub_egress_log(resolved_dir, pattern=pattern,
                                                        own_event=person.event_id, first=first)

    hook_results: Dict[str, Any] = {}
    for hook in _HOOKS:
        if hasattr(hook, "erase_person"):
            hook_name = getattr(hook, "name", hook.__class__.__name__)
            hook_results[hook_name] = hook.erase_person(person)

    _append_erasure_log(resolved_dir, "person", person_id, counts)
    return {"erased": True, "person_id": person_id, "counts": counts, "hooks": hook_results}


def erase_event(
    event_id: str,
    *,
    store: Optional[WorkspaceStore] = None,
    vectors: Optional[VectorStore] = None,
    traces_store: Optional[TraceStore] = None,
    data_dir: Optional[Path | str] = None,
) -> Dict[str, Any]:
    """Erase an entire event across workspace DB, vector chunks/files, traces, egress log, and hooks."""
    ws, vs, ts, resolved_dir = _resolve_stores(store, vectors, traces_store, data_dir)
    event = ws.get_event(event_id)
    if not event:
        return {"erased": False, "event_id": event_id, "reason": "not_found"}

    client_id = event.client_id
    event_markers: List[str] = [event_id, event.title or "", event.venue or ""]
    if client_id:
        cli = ws.get_client(client_id)
        if cli:
            event_markers.extend([cli.name or "", cli.email or "", cli.phone or ""])
    people = ws.list_people(event_id=event_id, include_withdrawn=True)
    for p in people:
        event_markers.extend(_person_markers(p))
    event_pattern = _build_marker_regex(event_markers)
    first_names = _build_marker_regex([p.name.split()[0] for p in people if p.name.split() and len(p.name.split()[0]) >= 4])

    counts: Dict[str, int] = {
        "events": 0,
        "clients": 0,
        "people": 0,
        "assignments": 0,
        "tasks": 0,
        "payments": 0,
        "notes": 0,
        "timeline_items": 0,
        "vector_chunks": 0,
        "files_removed": 0,
        "traces": 0,
        "egress_lines_scrubbed": 0,
    }

    with ws._get_connection() as conn:
        for table in ("people", "payments", "tasks", "timeline_items", "assignments", "notes"):
            counts[table] = conn.execute(f"DELETE FROM {table} WHERE event_id = ?", (event_id,)).rowcount
        counts["events"] = conn.execute("DELETE FROM events WHERE id = ?", (event_id,)).rowcount
        if client_id:
            remaining = conn.execute(
                "SELECT COUNT(*) FROM events WHERE client_id = ?", (client_id,)
            ).fetchone()[0]
            if remaining == 0:
                counts["clients"] = conn.execute("DELETE FROM clients WHERE id = ?", (client_id,)).rowcount

    _vacuum_sqlite(ws.db_path)

    if vs is not None:
        files_to_remove: List[Path] = []
        with vs._get_connection() as conn:
            conn.execute("PRAGMA secure_delete = ON")
            for df in conn.execute("SELECT filename, file_path FROM document_files WHERE event_id = ?", (event_id,)).fetchall():
                if df["file_path"]:
                    files_to_remove.append(Path(df["file_path"]))
            counts["vector_chunks"] = conn.execute(
                "DELETE FROM document_chunks WHERE event_id = ?", (event_id,)
            ).rowcount
            conn.execute("DELETE FROM document_files WHERE event_id = ?", (event_id,))
        _vacuum_sqlite(vs.db_path)
        counts["files_removed"] += _remove_uploads(files_to_remove, resolved_dir)

    if ts is not None and ts.path.exists():
        with contextlib.closing(ts._connect()) as conn, conn:
            conn.execute("PRAGMA foreign_keys = ON")
            conn.execute("PRAGMA secure_delete = ON")
            counts["traces"] = conn.execute("DELETE FROM traces WHERE event_id = ?", (event_id,)).rowcount
            if event_pattern:
                for tr in conn.execute("SELECT id, query, error FROM traces").fetchall():
                    q_new, q_hit = _scrub_text(tr["query"], event_pattern)
                    e_new, e_hit = _scrub_text(tr["error"], event_pattern)
                    if q_hit or e_hit:
                        conn.execute("UPDATE traces SET query = ?, error = ? WHERE id = ?", (q_new, e_new, tr["id"]))
                for tc in conn.execute("SELECT trace_id, seq, args FROM tool_calls").fetchall():
                    if _row_matches_markers(tc["args"], event_pattern):
                        conn.execute(
                            "UPDATE tool_calls SET args = ? WHERE trace_id = ? AND seq = ?",
                            (event_pattern.sub(REDACTED_MARKER, tc["args"]), tc["trace_id"], tc["seq"]),
                        )
        _vacuum_sqlite(ts.path)

    counts["egress_lines_scrubbed"] = _scrub_egress_log(
        resolved_dir,
        event_id=event_id,
        pattern=event_pattern,
        own_event=event_id,
        first=first_names,
    )

    hook_results: Dict[str, Any] = {}
    for hook in _HOOKS:
        if hasattr(hook, "erase_event"):
            hook_name = getattr(hook, "name", hook.__class__.__name__)
            hook_results[hook_name] = hook.erase_event(event_id)

    _append_erasure_log(resolved_dir, "event", event_id, counts)
    return {"erased": True, "event_id": event_id, "counts": counts, "hooks": hook_results}
