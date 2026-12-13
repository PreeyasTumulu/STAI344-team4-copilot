"""COP-97: retention and auto-delete, run with a fake clock (DPDP s8(7), s8(8))."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from core.observability.traces import TraceStore
from core.privacy import retention
from core.rag.store import VectorStore
from core.workspace.models import Assignment, Client, Event, Note, Payment, Task, TimelineItem, Vendor
from core.workspace.store import WorkspaceStore

IST = timezone(timedelta(hours=5, minutes=30))
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=IST)


def clock():
    return NOW


@pytest.fixture
def stores(tmp_path, egress_gate):
    ws = WorkspaceStore(str(tmp_path / "bicholia.db"))
    vs = VectorStore(str(tmp_path / "vector_store.db"))
    ts = TraceStore(tmp_path / "traces.db")
    return ws, vs, ts, tmp_path


def add_event(ws, event_id, title, when, client_name=None, client_id=None):
    if client_name:
        client_id = ws.create_client(Client(name=client_name, phone="9876543210")).id
    ev = ws.create_event(Event(id=event_id, title=title, event_date=when, client_id=client_id))
    vendor = ws.create_vendor(Vendor(name=f"{title} caterer", contact_name="Ramesh Kumar"))
    a = ws.create_assignment(Assignment(event_id=ev.id, vendor_id=vendor.id, quoted_amount=1000))
    ws.create_payment(Payment(assignment_id=a.id, event_id=ev.id, amount=500))
    ws.create_task(Task(event_id=ev.id, title="Call the florist"))
    ws.create_note(Note(event_id=ev.id, content="Bride's mother: +91 98765 43210"))
    ws.create_timeline_item(TimelineItem(event_id=ev.id, time="18:00", title="Baraat"))
    return ev, client_id


def run(stores, **kw):
    ws, vs, ts, folder = stores
    return retention.run_cleanup(store=ws, vectors=vs, traces_store=ts, data_dir=folder, now=clock, **kw)


def test_default_is_90_days_and_never_is_allowed(tmp_path):
    assert retention.get_days(tmp_path) == 90
    retention.set_days(None, tmp_path)
    assert retention.get_days(tmp_path) is None
    retention.set_days(30, tmp_path)
    assert retention.get_days(tmp_path) == 30
    with pytest.raises(ValueError):
        retention.set_days(0, tmp_path)


def test_event_past_retention_is_erased_with_everything_tied_to_it(stores):
    ws, vs, ts, folder = stores
    old, old_client = add_event(ws, "evt_mehta_wedding", "Mehta Wedding", NOW.date() - timedelta(days=91), "Priya Mehta")
    recent, _ = add_event(ws, "evt_shah_gala", "Shah Gala", NOW.date() - timedelta(days=89), "Ravi Shah")
    upcoming, _ = add_event(ws, "evt_rao_party", "Rao Party", NOW.date() + timedelta(days=10), "Anu Rao")
    doc = folder / "contract.pdf"
    doc.write_text("contract")
    vs.insert_chunks("contract.pdf", str(doc), "h", [{"chunk_id": "c1", "text": "Mehta contract", "page": 1, "chunk_index": 0,
                     "raw_text": "Mehta contract"}], [[0.1, 0.2]], event_id=old.id)

    report = run(stores)

    assert {e.id for e in ws.list_events()} == {recent.id, upcoming.id}
    assert ws.get_client(old_client) is None
    assert ws.list_tasks(event_id=old.id) == [] and ws.list_notes(old.id) == []
    assert ws.list_payments(event_id=old.id) == [] and ws.list_timeline_items(old.id) == []
    assert ws.list_assignments(event_id=old.id) == []
    assert len(ws.list_vendors()) == 3  # the vendor directory is shared, so it stays
    assert vs.file_paths(old.id) == [] and not doc.exists()
    assert report["events_erased"] == 1 and report["documents_erased"] == 1
    assert report["rows_erased"] >= 7  # event, client, task, note, payment, assignment, timeline


def test_original_files_outside_the_data_folder_are_kept(stores, tmp_path_factory):
    ws, vs, ts, folder = stores
    old, _ = add_event(ws, "evt_old", "Mehta Wedding", NOW.date() - timedelta(days=91), "Priya Mehta")
    own = tmp_path_factory.mktemp("planner") / "contract.pdf"
    own.write_text("contract")
    tracked = retention.ROOT / "evals" / "datasets" / "rag_docs" / "prd.pdf"  # in the repo, tracked by git
    removed = []
    real_unlink = retention.Path.unlink
    with pytest.MonkeyPatch.context() as mp:  # if the guard breaks, record it instead of deleting the sample
        mp.setattr(retention.Path, "unlink",
                   lambda self, **kw: removed.append(self) if self == tracked else real_unlink(self, **kw))
        for i, path in enumerate((own, tracked)):
            vs.insert_chunks(path.name, str(path), f"h{i}", [{"chunk_id": f"c{i}", "text": "Mehta", "page": 1,
                             "chunk_index": 0, "raw_text": "Mehta"}], [[0.1, 0.2]], event_id=old.id)
        report = run(stores)

    assert report["documents_erased"] == 2 and vs.file_paths(old.id) == []  # the index forgets both
    assert own.exists() and removed == []


def test_a_client_with_another_event_is_kept(stores):
    ws, *_ = stores
    old, client_id = add_event(ws, "evt_old", "Mehta Engagement", NOW.date() - timedelta(days=200), "Priya Mehta")
    add_event(ws, "evt_new", "Mehta Wedding", NOW.date() + timedelta(days=30), client_id=client_id)
    run(stores)
    assert ws.get_client(client_id) is not None


def test_never_keeps_events_but_still_drops_year_old_egress_lines(stores, egress_gate):
    ws, vs, ts, folder = stores
    retention.set_days(None, folder)
    add_event(ws, "evt_old", "Old Wedding", NOW.date() - timedelta(days=1000), "Priya Mehta")
    lines = [{"ts": (NOW - timedelta(days=400)).isoformat(), "dest": "api.groq.com"},
             {"ts": (NOW - timedelta(days=364)).isoformat(), "dest": "api.groq.com"},
             {"ts": NOW.isoformat(), "dest": "www.googleapis.com"}]
    (folder / "egress_log.jsonl").write_text("".join(json.dumps(l) + "\n" for l in lines) + "not json\n")

    report = run(stores)

    assert len(ws.list_events()) == 1
    assert report["events_erased"] == 0 and report["egress_lines_dropped"] == 1
    kept = (folder / "egress_log.jsonl").read_text().splitlines()
    assert len(kept) == 3 and "not json" in kept  # a line we can't read is never dropped


def test_trace_text_older_than_retention_is_cleared_but_numbers_stay(stores, monkeypatch):
    ws, vs, ts, folder = stores
    retention.set_days(30, folder)
    for i, age in enumerate((40, 10)):
        monkeypatch.setattr("core.observability.traces.datetime",
                            type("D", (), {"now": staticmethod(lambda age=age: NOW - timedelta(days=age))}))
        ts.record({"thread_id": f"t{i}", "query": "Call Priya Mehta", "metrics": {"latency_ms": 900.0},
                   "tool_results": [{"tool_name": "add_note", "args": {"text": "Priya"}}]})
    monkeypatch.undo()

    report = run(stores)

    rows = {t["id"]: t for t in ts.recent()}
    assert rows["t0"]["query"] is None and rows["t0"]["tool_calls"][0]["args"] == {}
    assert rows["t0"]["latency_ms"] == 900.0
    assert rows["t1"]["query"] == "Call Priya Mehta"
    assert report["trace_texts_cleared"] == 1
    assert run(stores)["trace_texts_cleared"] == 0  # already cleared


def test_every_cleanup_is_logged_with_counts_only(stores):
    ws, vs, ts, folder = stores
    add_event(ws, "evt_mehta_wedding", "Mehta Wedding", NOW.date() - timedelta(days=100), "Priya Mehta")
    run(stores)
    run(stores)  # nothing left to remove: no second line

    log = retention.read_log(folder)
    assert len(log) == 1
    text = (folder / retention.LOG_FILE).read_text()
    for personal in ("mehta", "priya", "9876543210", "evt_"):
        assert personal not in text.lower()
    assert log[0]["events_erased"] == 1 and log[0]["retention_days"] == 90
    assert log[0]["ts"].startswith("2026-12-14")


def test_events_without_a_date_are_left_alone(stores):
    ws, *_ = stores
    ws.create_event(Event(id="evt_undated", title="Someday Party"))
    assert run(stores)["events_erased"] == 0
    assert ws.get_event("evt_undated") is not None


def test_startup_runs_once_per_process_and_never_raises(monkeypatch):
    calls = []
    monkeypatch.setattr(retention, "_started", False)
    monkeypatch.setattr(retention, "run_cleanup", lambda: calls.append(1) or (_ for _ in ()).throw(RuntimeError("locked")))
    assert retention.run_on_startup() is None  # the error is logged, not raised
    assert retention.run_on_startup() is None
    assert calls == [1]
