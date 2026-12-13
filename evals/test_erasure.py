"""Erasure proof (COP-110, DPDP s8(7) and s12): seed a person with a unique marker in every store,
erase, then search the raw bytes of every file in the data folder. Zero hits, or the test fails.

Raw bytes, not SQL: a deleted SQLite row can stay readable in the file until its page is reused.

What is proven today: erasing an **event** (the retention clean-up, COP-97). Two parts wait for
other tickets and are marked xfail(strict), so they turn red the day the feature lands and the
marker has to be removed:
- the local Gmail and Calendar copies (COP-106)
- erase and export of one **person**, `core/privacy/subject.py` (COP-101)
"""
import importlib.util
import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from core.integrations.gmail_inbox import GmailInbox
from core.integrations.google_calendar import GoogleCalendar
from core.observability.traces import TraceStore
from core.privacy import retention
from core.rag.store import VectorStore
from core.workspace.models import Assignment, Client, Event, Note, Payment, Task, TimelineItem, Vendor
from core.workspace.store import WorkspaceStore

NOW = datetime(2026, 12, 14, 9, 0, tzinfo=timezone(timedelta(hours=5, minutes=30)))
MARKER = "Zyxwina"  # a name that can't appear by chance
PHONE = "9876501234"
OTHER = "Quorvath"  # someone else's data, which must survive
EVENT = f"evt_{MARKER.lower()}_wedding"  # event IDs are made from titles, so they carry the name


class World:
    def __init__(self, folder):
        self.folder = folder
        self.ws = WorkspaceStore(str(folder / "bicholia.db"))
        self.vs = VectorStore(str(folder / "vector_store.db"))
        self.ts = TraceStore(folder / "traces.db")

    def seed_event(self, event_id, name, when):
        ws = self.ws
        client = ws.create_client(Client(name=f"{name} Mehta", phone=PHONE if name == MARKER else "9000000000",
                                         email=f"{name.lower()}@example.com", notes=f"{name} prefers calls"))
        ws.create_event(Event(id=event_id, title=f"{name} wedding", event_date=when, client_id=client.id,
                              venue=f"{name} farmhouse", notes=f"{name}'s family is vegetarian"))
        vendor = ws.create_vendor(Vendor(name="Royal Feast", contact_name="Ramesh Kumar"))
        a = ws.create_assignment(Assignment(event_id=event_id, vendor_id=vendor.id, notes=f"ask {name}"))
        ws.create_payment(Payment(assignment_id=a.id, event_id=event_id, amount=500, notes=f"paid by {name}"))
        ws.create_task(Task(event_id=event_id, title=f"Call {name}"))
        ws.create_timeline_item(TimelineItem(event_id=event_id, time="18:00", title=f"{name} enters"))
        for i in range(40):  # enough rows to fill whole pages, as in real use
            ws.create_note(Note(event_id=event_id, content=f"{name} note {i} " + "x" * 200))
        doc = self.folder / f"{name}_contract.txt"
        doc.write_text(f"Contract for {name} Mehta")
        self.vs.insert_chunks(doc.name, str(doc), f"hash-{name}", [
            {"chunk_id": f"{name}-{i}", "text": f"{name} clause {i}", "page": 1, "chunk_index": i,
             "raw_text": f"{name} clause {i} " + "y" * 200} for i in range(40)],
            [[0.1, 0.2]] * 40, event_id=event_id)
        self.ts.record({"thread_id": uuid.uuid4().hex, "query": f"When does {name} arrive?", "active_event_id": event_id,
                        "metrics": {}, "tool_results": [
                            {"tool_name": "add_task", "args": {"event_id": event_id, "title": f"Call {name}"}}]})
        with (self.folder / "egress_log.jsonl").open("a") as f:
            f.write(json.dumps({"ts": NOW.isoformat(), "dest": "api.open-meteo.com", "event_id": event_id}) + "\n")

    def seed_google_copies(self, event_id, name):
        GmailInbox(self.ws), GoogleCalendar(self.ws)  # create their tables
        with self.ws._get_connection() as conn:
            conn.execute("INSERT INTO emails (gmail_id, thread_id, inbound, sender, subject, received_utc, body, event_id)"
                         " VALUES ('g1', 'th1', 1, ?, ?, '2026-09-01T00:00:00Z', ?, ?)",
                         (f"{name}@example.com", f"{name} menu", f"{name} is allergic to nuts", event_id))
            conn.execute("INSERT INTO cal_entries (google_id, title, start_utc, end_utc, event_id, synced_at)"
                         " VALUES ('c1', ?, '2026-09-01', '2026-09-01', ?, '2026-09-01')", (f"Meet {name}", event_id))

    def cleanup(self):
        return retention.run_cleanup(store=self.ws, vectors=self.vs, traces_store=self.ts, data_dir=self.folder,
                                     now=lambda: NOW)

    def files_with(self, *needles):
        """Files whose name or raw bytes contain any needle (case-insensitive)."""
        hits = []
        for path in sorted(p for p in self.folder.rglob("*") if p.is_file()):
            data = path.read_bytes().lower() + path.name.lower().encode()
            hits += [f"{path.name}: {n}" for n in needles if n.lower().encode() in data]
        return hits


@pytest.fixture
def world(tmp_path, egress_gate):
    w = World(tmp_path)
    w.seed_event(EVENT, MARKER, NOW.date() - timedelta(days=91))
    w.seed_event("evt_other", OTHER, NOW.date() + timedelta(days=30))
    return w


def test_the_search_finds_the_marker_in_every_store_before_the_erase(world):
    found = {hit.split(":")[0] for hit in world.files_with(MARKER)}
    assert found == {"bicholia.db", "vector_store.db", "traces.db", "egress_log.jsonl", f"{MARKER}_contract.txt"}


def test_erasing_an_event_leaves_no_trace_in_any_file(world):
    report = world.cleanup()
    assert report["events_erased"] == 1
    assert world.files_with(MARKER, PHONE) == []


def test_erasing_an_event_keeps_the_other_event_whole(world):
    world.cleanup()
    found = {hit.split(":")[0] for hit in world.files_with(OTHER)}
    assert found == {"bicholia.db", "vector_store.db", "traces.db", f"{OTHER}_contract.txt"}
    assert len(world.ws.list_notes("evt_other")) == 40
    assert any(OTHER in (t["query"] or "") for t in world.ts.recent())
    lines = [json.loads(l) for l in (world.folder / "egress_log.jsonl").read_text().splitlines()]
    assert [l["event_id"] for l in lines] == [None, "evt_other"]  # the line stays for a year, the name goes


@pytest.mark.xfail(strict=True, reason="COP-106: event erase does not cover the Gmail and Calendar copies yet")
def test_erasing_an_event_removes_the_google_copies(world):
    world.seed_google_copies(EVENT, MARKER)
    world.cleanup()
    assert world.files_with(MARKER) == []


@pytest.mark.xfail(strict=True, reason="COP-101: core/privacy/subject.py (erase_person, export_person) does not exist yet")
def test_person_erase_and_export_exist():
    # When this turns red: add the person proof here (seed, export holds every seeded row, erase_person,
    # files_with(MARKER) == []) and delete this placeholder.
    assert importlib.util.find_spec("core.privacy.subject") is not None
