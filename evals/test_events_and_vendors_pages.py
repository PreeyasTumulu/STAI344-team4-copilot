"""Unit and integration tests for Events board and Vendor directory (COP-69 / U-12)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.workspace.models import (
    Assignment,
    AssignmentStatus,
    Client,
    Event,
    EventStatus,
    Payment,
    PaymentStatus,
    Vendor,
    VendorCategory,
)
from core.workspace.store import WorkspaceStore


class TestEventsAndVendorsPages(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_bicholia.db")
        self.store = WorkspaceStore(db_path=self.db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_vendor_custom_fields_storage_and_retrieval(self):
        """Verifies that category-specific custom specifications persist and deserialize properly."""
        v = self.store.create_vendor(Vendor(
            name="Spice Route Caterers",
            category=VendorCategory.CATERING,
            custom_fields={
                "per_plate_price": 1600,
                "dietary": "Veg & Non-Veg",
                "min_guarantee": 250,
            },
        ))
        self.assertIsNotNone(v.id)
        self.assertEqual(v.custom_fields["per_plate_price"], 1600)
        self.assertEqual(v.custom_fields["dietary"], "Veg & Non-Veg")

        # Fetch fresh from DB
        fetched = self.store.get_vendor(v.id)
        self.assertIsNotNone(fetched)
        self.assertIsInstance(fetched.custom_fields, dict)
        self.assertEqual(fetched.custom_fields.get("min_guarantee"), 250)

    def test_update_vendor_custom_fields(self):
        """Verifies update_vendor updates custom fields without data loss."""
        v = self.store.create_vendor(Vendor(
            name="Grand Ballroom",
            category=VendorCategory.VENUE,
            custom_fields={"capacity": 400},
        ))
        updated = self.store.update_vendor(v.id, {
            "custom_fields": {"capacity": 550, "curfew": "11:00 PM"},
            "contact_name": "General Manager",
        })
        self.assertEqual(updated.contact_name, "General Manager")
        self.assertEqual(updated.custom_fields["capacity"], 550)
        self.assertEqual(updated.custom_fields["curfew"], "11:00 PM")

    def test_extended_event_and_assignment_statuses(self):
        """Verifies extended status choices (Inquiry, Booked, Final Week, Done, Deposit Paid, Paid in Full)."""
        evt = self.store.create_event(Event(
            title="Sharma Reception",
            status=EventStatus.INQUIRY,
        ))
        self.assertEqual(evt.status, EventStatus.INQUIRY)

        evt_updated = self.store.update_event(evt.id, {"status": EventStatus.FINAL_WEEK})
        self.assertEqual(evt_updated.status, EventStatus.FINAL_WEEK)

        vnd = self.store.create_vendor(Vendor(name="DJ Rohit", category=VendorCategory.MUSIC_DJ))
        asg = self.store.create_assignment(Assignment(
            event_id=evt.id,
            vendor_id=vnd.id,
            role="DJ & Lighting Rig",
            quoted_amount=80000.0,
            contracted_amount=75000.0,
            status=AssignmentStatus.DEPOSIT_PAID,
        ))
        self.assertEqual(asg.status, AssignmentStatus.DEPOSIT_PAID)

        asg_paid = self.store.update_assignment_status(asg.id, AssignmentStatus.PAID_IN_FULL)
        self.assertEqual(asg_paid.status, AssignmentStatus.PAID_IN_FULL)

    def test_kanban_stage_partitioning(self):
        """Verifies that events partition correctly into the 5 Kanban stages."""
        stages = [
            ("Inquiry", ["inquiry"]),
            ("Booked", ["booked", "confirmed"]),
            ("Planning", ["planning"]),
            ("Final Week", ["final_week", "in_progress"]),
            ("Done", ["done", "completed"]),
        ]
        e1 = self.store.create_event(Event(title="E1", status=EventStatus.INQUIRY))
        e2 = self.store.create_event(Event(title="E2", status=EventStatus.BOOKED))
        e3 = self.store.create_event(Event(title="E3", status=EventStatus.PLANNING))
        e4 = self.store.create_event(Event(title="E4", status=EventStatus.FINAL_WEEK))
        e5 = self.store.create_event(Event(title="E5", status=EventStatus.DONE))

        all_events = self.store.list_events()
        for stage_name, match_statuses in stages:
            matching = [
                e for e in all_events
                if (e.status.value if isinstance(e.status, EventStatus) else str(e.status)) in match_statuses
            ]
            self.assertEqual(len(matching), 1, f"Expected 1 event in stage {stage_name}")

    def test_budget_financial_rollups(self):
        """Verifies planned vs committed vs paid rollups for an event."""
        evt = self.store.create_event(Event(
            title="Royal Gala",
            budget=1000000.0,
        ))
        v1 = self.store.create_vendor(Vendor(name="V1", category=VendorCategory.VENUE))
        v2 = self.store.create_vendor(Vendor(name="V2", category=VendorCategory.CATERING))

        asg1 = self.store.create_assignment(Assignment(
            event_id=evt.id, vendor_id=v1.id, contracted_amount=400000.0, status=AssignmentStatus.CONTRACTED
        ))
        asg2 = self.store.create_assignment(Assignment(
            event_id=evt.id, vendor_id=v2.id, quoted_amount=300000.0, status=AssignmentStatus.QUOTED
        ))

        self.store.create_payment(Payment(
            event_id=evt.id, assignment_id=asg1.id, vendor_id=v1.id, amount=150000.0, status=PaymentStatus.PAID
        ))
        self.store.create_payment(Payment(
            event_id=evt.id, assignment_id=asg1.id, vendor_id=v1.id, amount=250000.0, status=PaymentStatus.PENDING
        ))

        asgs = self.store.list_assignments(event_id=evt.id)
        pmts = self.store.list_payments(event_id=evt.id)

        committed = sum(a.contracted_amount or a.quoted_amount or 0.0 for a in asgs)
        paid = sum(p.amount for p in pmts if p.status == PaymentStatus.PAID)
        unpaid = sum(p.amount for p in pmts if p.status != PaymentStatus.PAID)
        remaining = evt.budget - committed

        self.assertEqual(committed, 700000.0)
        self.assertEqual(paid, 150000.0)
        self.assertEqual(unpaid, 250000.0)
        self.assertEqual(remaining, 300000.0)


if __name__ == "__main__":
    unittest.main()
