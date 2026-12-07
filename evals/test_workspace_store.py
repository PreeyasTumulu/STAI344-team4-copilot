"""Unit tests for Bicholia workspace data models and SQLite store (COP-57).
Compatible with both pytest and python's standard unittest.
"""
import os
import shutil
import tempfile
import unittest
from datetime import date, timedelta

from core.workspace.models import (
    Client, Event, Vendor, Assignment, Task, Payment, Note, TimelineItem,
    EventStatus, VendorCategory, AssignmentStatus, PaymentStatus,
)
from core.workspace.store import CURRENT_SCHEMA_VERSION, WorkspaceStore
from scripts.seed_workspace import seed_workspace


class TestWorkspaceStore(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_file = os.path.join(self.test_dir, "test_bicholia.db")
        self.store = WorkspaceStore(self.db_file)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_schema_version_initialized(self):
        with self.store._get_connection() as conn:
            cursor = conn.execute("SELECT version FROM schema_version ORDER BY version ASC")
            versions = [r[0] for r in cursor.fetchall()]
            self.assertEqual(versions, list(range(1, CURRENT_SCHEMA_VERSION + 1)))

    def test_client_crud(self):
        cli = self.store.create_client(Client(name="Aarav Mehta", email="aarav@mehta.in", phone="1234567890", notes="VIP"))
        self.assertTrue(cli.id.startswith("cli_"))
        self.assertEqual(cli.name, "Aarav Mehta")

        fetched = self.store.get_client(cli.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.name, "Aarav Mehta")
        self.assertEqual(fetched.email, "aarav@mehta.in")

        all_clients = self.store.list_clients()
        self.assertEqual(len(all_clients), 1)
        self.assertEqual(all_clients[0].id, cli.id)

    def test_event_crud(self):
        cli = self.store.create_client(Client(name="Priya Sharma"))
        evt_date = date.today() + timedelta(days=30)
        evt = self.store.create_event(Event(
            title="Priya Wedding",
            event_type="wedding",
            client_id=cli.id,
            event_date=evt_date,
            venue="Heritage Haveli",
            guest_count=250,
            budget=1500000.0,
            status=EventStatus.PLANNING,
            notes="Royal pink theme"
        ))
        self.assertTrue(evt.id.startswith("evt_"))
        self.assertEqual(evt.title, "Priya Wedding")
        self.assertEqual(evt.event_date, evt_date)
        self.assertEqual(evt.status, EventStatus.PLANNING)

        # Get
        fetched = self.store.get_event(evt.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.guest_count, 250)
        self.assertEqual(fetched.event_date, evt_date)

        # Update
        updated = self.store.update_event(evt.id, {"status": EventStatus.CONFIRMED, "guest_count": 300})
        self.assertIsNotNone(updated)
        self.assertEqual(updated.status, EventStatus.CONFIRMED)
        self.assertEqual(updated.guest_count, 300)

        # List
        planning_events = self.store.list_events(status="planning")
        self.assertEqual(len(planning_events), 0)
        confirmed_events = self.store.list_events(status="confirmed")
        self.assertEqual(len(confirmed_events), 1)

    def test_vendor_crud(self):
        ven = self.store.create_vendor(Vendor(
            name="Flora Luxe",
            category=VendorCategory.FLORIST,
            contact_name="Farhan",
            email="farhan@floraluxe.com",
            phone="9876543210",
            rating=4.9,
            notes="High quality orchids"
        ))
        self.assertTrue(ven.id.startswith("ven_"))
        self.assertEqual(ven.category, VendorCategory.FLORIST)
        self.assertEqual(ven.rating, 4.9)

        fetched = self.store.get_vendor(ven.id)
        self.assertIsNotNone(fetched)
        self.assertEqual(fetched.name, "Flora Luxe")

        florists = self.store.list_vendors(category="florist")
        self.assertEqual(len(florists), 1)
        caterers = self.store.list_vendors(category="catering")
        self.assertEqual(len(caterers), 0)

    def test_assignment_and_status_update(self):
        evt = self.store.create_event(Event(title="Gala Dinner"))
        ven = self.store.create_vendor(Vendor(name="Sound Masters", category=VendorCategory.MUSIC_DJ))

        asg = self.store.create_assignment(Assignment(
            event_id=evt.id,
            vendor_id=ven.id,
            role="Main Stage Audio",
            quoted_amount=50000.0,
            status=AssignmentStatus.INQUIRY
        ))
        self.assertTrue(asg.id.startswith("asg_"))
        self.assertEqual(asg.status, AssignmentStatus.INQUIRY)

        # List assignments by event
        by_event = self.store.list_assignments(event_id=evt.id)
        self.assertEqual(len(by_event), 1)
        self.assertEqual(by_event[0].vendor_id, ven.id)

        # Update status
        updated = self.store.update_assignment_status(asg.id, AssignmentStatus.CONTRACTED)
        self.assertIsNotNone(updated)
        self.assertEqual(updated.status, AssignmentStatus.CONTRACTED)

    def test_task_crud_and_toggle(self):
        evt = self.store.create_event(Event(title="Tech Expo"))
        due = date.today() + timedelta(days=7)
        task = self.store.create_task(Task(
            event_id=evt.id,
            title="Book keynote speaker hotel",
            due_date=due,
            owner="Gayatri"
        ))
        self.assertTrue(task.id.startswith("tsk_"))
        self.assertFalse(task.is_done)
        self.assertEqual(task.due_date, due)

        # List open tasks
        open_tasks = self.store.list_tasks(event_id=evt.id, is_done=False)
        self.assertEqual(len(open_tasks), 1)

        # Mark done
        done_task = self.store.set_task_done(task.id, is_done=True)
        self.assertTrue(done_task.is_done)

        open_tasks_now = self.store.list_tasks(event_id=evt.id, is_done=False)
        self.assertEqual(len(open_tasks_now), 0)
        done_tasks_now = self.store.list_tasks(event_id=evt.id, is_done=True)
        self.assertEqual(len(done_tasks_now), 1)

    def test_payments_and_payments_due(self):
        evt = self.store.create_event(Event(title="Award Show"))
        ven = self.store.create_vendor(Vendor(name="Stage Craft", category=VendorCategory.DECOR))
        asg = self.store.create_assignment(Assignment(event_id=evt.id, vendor_id=ven.id, role="Stage Setup"))

        today = date.today()
        # Payment due in 5 days (within 30 days)
        p1 = self.store.create_payment(Payment(
            assignment_id=asg.id,
            amount=25000.0,
            due_date=today + timedelta(days=5),
            status=PaymentStatus.PENDING
        ))
        # Payment due in 60 days (outside 30 days)
        p2 = self.store.create_payment(Payment(
            assignment_id=asg.id,
            amount=50000.0,
            due_date=today + timedelta(days=60),
            status=PaymentStatus.PENDING
        ))
        # Payment already paid
        p3 = self.store.create_payment(Payment(
            assignment_id=asg.id,
            amount=10000.0,
            due_date=today - timedelta(days=2),
            paid_date=today - timedelta(days=1),
            status=PaymentStatus.PAID
        ))

        due_30 = self.store.list_payments_due(days=30)
        self.assertEqual(len(due_30), 1)
        self.assertEqual(due_30[0].id, p1.id)
        self.assertEqual(due_30[0].amount, 25000.0)

        due_90 = self.store.list_payments_due(days=90)
        self.assertEqual(len(due_90), 2)

    def test_notes(self):
        evt = self.store.create_event(Event(title="Family Reunion"))
        note = self.store.create_note(Note(event_id=evt.id, content="Ensure wheelchair accessibility.", author="Preeyas"))
        self.assertTrue(note.id.startswith("not_"))

        notes = self.store.list_notes(evt.id)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].content, "Ensure wheelchair accessibility.")

    def test_seed_workspace_fixture(self):
        seeded_db = os.path.join(self.test_dir, "seeded.db")
        s = seed_workspace(seeded_db)

        events = s.list_events()
        self.assertEqual(len(events), 3)

        vendors = s.list_vendors()
        self.assertEqual(len(vendors), 12)

        payments_due = s.list_payments_due(days=30)
        self.assertGreaterEqual(len(payments_due), 3)

        timeline = s.list_timeline_items("evt_mehta_wedding")
        self.assertEqual(len(timeline), 3)
        self.assertEqual([t.time for t in timeline], sorted(t.time for t in timeline))

    def test_timeline_crud_and_vendor_export(self):
        evt = self.store.create_event(Event(title="Kapoor Sangeet", venue="Taj Lands End"))
        vnd = self.store.create_vendor(Vendor(name="Beat Box DJ", category=VendorCategory.MUSIC_DJ))

        # Insert out of chronological order to verify sorting
        t2 = self.store.create_timeline_item(TimelineItem(
            event_id=evt.id, time="20:00", title="After-party DJ set",
            vendor_id=vnd.id, call_time="17:00", notes="Bring smoke machine",
        ))
        t1 = self.store.create_timeline_item(TimelineItem(
            event_id=evt.id, time="18:00", title="Family performances",
            vendor_id=vnd.id, call_time="17:00",
        ))
        self.assertTrue(t1.id.startswith("tl_"))

        items = self.store.list_timeline_items(evt.id)
        self.assertEqual([i.time for i in items], ["18:00", "20:00"])

        # Move t2 earlier
        moved = self.store.update_timeline_item(t2.id, {"time": "17:30", "call_time": "15:30"})
        self.assertEqual(moved.time, "17:30")
        self.assertEqual(moved.call_time, "15:30")
        items_after = self.store.list_timeline_items(evt.id)
        self.assertEqual([i.id for i in items_after], [t2.id, t1.id])

        # Export run of show for vendor
        export_txt = self.store.export_vendor_run_of_show(evt.id, vnd.id)
        self.assertIn("Beat Box DJ", export_txt)
        self.assertIn("Kapoor Sangeet", export_txt)
        self.assertIn("15:30", export_txt)
        self.assertIn("17:30 | After-party DJ set", export_txt)

        # Delete
        self.assertTrue(self.store.delete_timeline_item(t1.id))
        self.assertIsNone(self.store.get_timeline_item(t1.id))


if __name__ == "__main__":
    unittest.main()


def test_seed_script_writes_where_the_app_reads(tmp_path):
    """`BICHOLIA_DATA_DIR=... python scripts/seed_workspace.py` (demo script) must seed that folder."""
    import os
    import subprocess
    import sys

    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    env = {**os.environ, "BICHOLIA_DATA_DIR": str(tmp_path / "demo")}
    out = subprocess.run([sys.executable, os.path.join(root, "scripts", "seed_workspace.py")], env=env,
                         cwd=root, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert (tmp_path / "demo" / "bicholia.db").exists()
    assert str(tmp_path / "demo") in out.stdout
