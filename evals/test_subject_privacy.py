"""Unit tests and raw-byte erasure proofs for COP-101: export/erase per person and event."""
import csv
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

from core.observability.traces import TraceStore
from core.privacy.subject import (
    clear_hooks,
    erase_event,
    erase_person,
    export_event,
    export_person,
    register_hook,
)
from core.rag.store import VectorStore
from core.workspace.models import (
    Assignment,
    Client,
    ConsentSource,
    Event,
    Note,
    Payment,
    Person,
    PersonRole,
    Task,
    TimelineItem,
    Vendor,
)
from core.workspace.store import WorkspaceStore


class _FakeHook:
    name = "google_stub"

    def __init__(self):
        self.erased_people = []
        self.erased_events = []

    def export_person(self, person):
        return {"emails": [f"msg for {person.name}"]}

    def export_event(self, event_id):
        return {"calendar_holds": [f"hold for {event_id}"]}

    def erase_person(self, person):
        self.erased_people.append(person.id)
        return {"deleted": 1}

    def erase_event(self, event_id):
        self.erased_events.append(event_id)
        return {"deleted": 2}


class TestSubjectPrivacy(unittest.TestCase):
    def setUp(self):
        clear_hooks()
        self.tmpdir = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmpdir.name)
        self.ws = WorkspaceStore(str(self.dir / "bicholia.db"))
        self.vs = VectorStore(str(self.dir / "vector_store.db"))
        self.ts = TraceStore(self.dir / "traces.db")

        self.marker = "Zyxwina"
        self.phone = "9876501234"
        self.email = "zyxwina.mehta@example.com"
        self.other = "Quorvath"

        cli_z = self.ws.create_client(Client(name=f"{self.marker} Mehta", email=self.email, phone=self.phone))
        cli_o = self.ws.create_client(Client(name=f"{self.other} Rao", email="quorvath@example.com", phone="9000000001"))

        self.ws.create_event(Event(
            id="evt_zyxwina",
            title="Zyxwina Wedding",
            event_type="wedding",
            client_id=cli_z.id,
            venue="Lake Palace",
            notes=f"VIP coordinator: {self.marker} Mehta",
        ))
        self.ws.create_event(Event(
            id="evt_other",
            title="Quorvath Gala",
            event_type="corporate",
            client_id=cli_o.id,
            venue="Grand Hall",
        ))

        self.person_z = self.ws.create_person(Person(
            id="per_zyx",
            name=f"{self.marker} Mehta",
            role=PersonRole.CLIENT,
            event_id="evt_zyxwina",
            email=self.email,
            phone=self.phone,
            purpose="Wedding coordination",
            notice_version="v1.0",
            consent_source=ConsentSource.FORM,
        ))
        self.person_o = self.ws.create_person(Person(
            id="per_other",
            name=f"{self.other} Rao",
            role=PersonRole.CLIENT,
            event_id="evt_other",
            email="quorvath@example.com",
            phone="9000000001",
            purpose="Gala planning",
        ))

        vendor = self.ws.create_vendor(Vendor(name="Royal Catering", contact_name="Ramesh"))
        asg = self.ws.create_assignment(Assignment(event_id="evt_zyxwina", vendor_id=vendor.id))
        self.ws.create_payment(Payment(assignment_id=asg.id, event_id="evt_zyxwina", amount=5000.0, notes=f"Paid by {self.marker}"))
        self.ws.create_task(Task(event_id="evt_zyxwina", title=f"Confirm seating with {self.marker}"))
        self.ws.create_timeline_item(TimelineItem(event_id="evt_zyxwina", time="18:00", title=f"{self.marker} entry"))
        for i in range(30):
            self.ws.create_note(Note(event_id="evt_zyxwina", content=f"{self.marker} note {i} " + "a" * 180))
        self.ws.create_note(Note(event_id="evt_other", content=f"{self.other} safe note"))

        z_doc = self.dir / f"{self.marker}_contract.txt"
        z_doc.write_text(f"Agreement with {self.marker} Mehta ({self.email})", encoding="utf-8")
        o_doc = self.dir / f"{self.other}_contract.txt"
        o_doc.write_text(f"Agreement with {self.other} Rao", encoding="utf-8")

        self.vs.insert_chunks(
            z_doc.name, str(z_doc), "hash-z",
            [{"chunk_id": f"z-{i}", "text": f"{self.marker} term {i}", "page": 1, "chunk_index": i,
              "raw_text": f"{self.marker} raw {i} " + "b" * 180} for i in range(25)],
            [[0.1, 0.2]] * 25,
            event_id="evt_zyxwina",
        )
        self.vs.insert_chunks(
            o_doc.name, str(o_doc), "hash-o",
            [{"chunk_id": "o-0", "text": f"{self.other} term 0", "page": 1, "chunk_index": 0,
              "raw_text": f"{self.other} raw 0"}],
            [[0.2, 0.3]],
            event_id="evt_other",
        )

        self.ts.record({
            "thread_id": "tr_z",
            "query": f"When is {self.marker} arriving?",
            "active_event_id": "evt_zyxwina",
            "metrics": {},
            "tool_results": [{"tool_name": "add_task", "args": {"event_id": "evt_zyxwina", "title": f"Call {self.marker}"}}],
        })
        self.ts.record({
            "thread_id": "tr_o",
            "query": f"Status for {self.other}?",
            "active_event_id": "evt_other",
            "metrics": {},
            "tool_results": [],
        })

        with (self.dir / "egress_log.jsonl").open("w", encoding="utf-8") as f:
            f.write(json.dumps({"ts": "2026-12-01T10:00:00Z", "dest": "api.open-meteo.com", "event_id": "evt_zyxwina", "note": self.marker}) + "\n")
            f.write(json.dumps({"ts": "2026-12-01T10:05:00Z", "dest": "api.open-meteo.com", "event_id": "evt_other"}) + "\n")

    def tearDown(self):
        clear_hooks()
        self.tmpdir.cleanup()

    def _files_containing(self, *needles: str) -> list[str]:
        hits = []
        for path in sorted(p for p in self.dir.rglob("*") if p.is_file()):
            blob = path.read_bytes().lower() + path.name.lower().encode()
            for n in needles:
                if n.lower().encode() in blob:
                    hits.append(f"{path.name}:{n}")
        return hits

    def test_export_person_json_and_csv_and_hooks(self):
        hook = _FakeHook()
        register_hook(hook)

        json_out = export_person(
            "per_zyx", store=self.ws, vectors=self.vs, traces_store=self.ts, data_dir=self.dir, fmt="json"
        )
        bundle = json.loads(json_out)
        self.assertEqual(bundle["scope"], "person")
        self.assertEqual(bundle["person"]["name"], f"{self.marker} Mehta")
        self.assertEqual(len(bundle["notes"]), 30)
        self.assertEqual(len(bundle["document_chunks"]), 25)
        self.assertEqual(len(bundle["traces"]), 1)
        self.assertEqual(bundle["hooks"]["google_stub"], {"emails": [f"msg for {self.marker} Mehta"]})

        csv_out = export_person(
            "per_zyx", store=self.ws, vectors=self.vs, traces_store=self.ts, data_dir=self.dir, fmt="csv"
        )
        rows = list(csv.reader(io.StringIO(csv_out)))
        self.assertEqual(rows[0], ["section", "record_id", "field", "value"])
        self.assertTrue(any(r[0] == "person" and r[3] == f"{self.marker} Mehta" for r in rows))

    def test_export_event_json_and_csv(self):
        hook = _FakeHook()
        register_hook(hook)

        bundle = export_event(
            "evt_zyxwina", store=self.ws, vectors=self.vs, traces_store=self.ts, data_dir=self.dir
        )
        self.assertEqual(bundle["event"]["id"], "evt_zyxwina")
        self.assertEqual(len(bundle["people"]), 1)
        self.assertEqual(len(bundle["assignments"]), 1)
        self.assertEqual(len(bundle["tasks"]), 1)
        self.assertEqual(len(bundle["payments"]), 1)
        self.assertEqual(bundle["hooks"]["google_stub"], {"calendar_holds": ["hold for evt_zyxwina"]})

        csv_out = export_event(
            "evt_zyxwina", store=self.ws, vectors=self.vs, traces_store=self.ts, data_dir=self.dir, fmt="csv"
        )
        self.assertIn("evt_zyxwina", csv_out)

    def test_erase_person_wipes_all_raw_bytes_and_preserves_event(self):
        hook = _FakeHook()
        register_hook(hook)

        guest_marker = "Xylopha"
        guest_email = "xylopha.rao@example.com"
        guest_phone = "9811122233"
        guest = self.ws.create_person(Person(
            id="per_guest_xyl",
            name=f"{guest_marker} Patel",
            role=PersonRole.GUEST,
            event_id="evt_other",
            email=guest_email,
            phone=guest_phone,
            purpose="Seating & catering",
        ))
        self.ws.create_note(Note(event_id="evt_other", content=f"Seat {guest_marker} near family"))
        self.vs.insert_chunks(
            "seating.txt",
            str(self.dir / "seating.txt"),
            "hash-seat",
            [{"chunk_id": "seat-1", "text": f"Table 2: {guest_marker} Patel", "page": 1, "chunk_index": 0,
              "raw_text": f"VIP {guest_marker} ({guest_email})"}],
            [[0.3, 0.4]],
            event_id="evt_other",
        )
        self.ts.record({
            "thread_id": "tr_xyl",
            "query": f"Is {guest_marker} vegetarian?",
            "active_event_id": "evt_other",
            "metrics": {},
            "tool_results": [],
        })
        with (self.dir / "egress_log.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": "2026-12-02T10:00:00Z", "dest": "groq", "note": guest_marker}) + "\n")

        self.assertTrue(len(self._files_containing(guest_marker, guest_phone, guest_email)) >= 4)

        res = erase_person(guest.id, store=self.ws, vectors=self.vs, traces_store=self.ts, data_dir=self.dir)
        self.assertTrue(res["erased"])
        self.assertEqual(hook.erased_people, [guest.id])
        self.assertIsNone(self.ws.get_person(guest.id))

        # Zero raw bytes for erased guest anywhere in data_dir!
        self.assertEqual(self._files_containing(guest_marker, guest_phone, guest_email), [])

        # Shared event & other person remain intact
        self.assertIsNotNone(self.ws.get_person("per_other"))
        self.assertIsNotNone(self.ws.get_event("evt_other"))

        # Audit log records metadata only (target_hash, zero PII)
        audit_text = (self.dir / "erasure_log.jsonl").read_text(encoding="utf-8")
        self.assertIn('"scope": "person"', audit_text)
        self.assertIn('"target_hash":', audit_text)
        self.assertNotIn(guest_marker, audit_text)
        self.assertNotIn(guest_email, audit_text)
        self.assertNotIn(guest_phone, audit_text)

    def test_erase_event_wipes_all_raw_bytes_and_keeps_other_event(self):
        hook = _FakeHook()
        register_hook(hook)

        res = erase_event("evt_zyxwina", store=self.ws, vectors=self.vs, traces_store=self.ts, data_dir=self.dir)
        self.assertTrue(res["erased"])
        self.assertEqual(hook.erased_events, ["evt_zyxwina"])
        self.assertIsNone(self.ws.get_event("evt_zyxwina"))
        self.assertEqual(self._files_containing(self.marker, self.phone, self.email), [])

        # Audit log exists and contains zero PII or event name
        audit_text = (self.dir / "erasure_log.jsonl").read_text(encoding="utf-8")
        self.assertIn('"scope": "event"', audit_text)
        self.assertIn('"target_hash":', audit_text)
        self.assertNotIn(self.marker, audit_text)

        # Other event remains whole
        self.assertIsNotNone(self.ws.get_event("evt_other"))
        self.assertEqual(len(self.ws.list_notes("evt_other")), 1)
        self.assertEqual(len(self.ts.recent(event_id="evt_other")), 1)


if __name__ == "__main__":
    unittest.main()
