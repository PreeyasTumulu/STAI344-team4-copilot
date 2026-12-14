"""Unit tests for COP-100: People and consent register."""
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime

from core.tools.registry import ToolRisk
from core.tools.workspace_tools import build_workspace_tools
from core.workspace import ConsentSource, Event, Person, PersonRole, WorkspaceStore
from core.workspace.store import CURRENT_SCHEMA_VERSION
from scripts.seed_workspace import seed_workspace


class TestPeopleRegister(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_people.db")
        self.store = seed_workspace(self.db_path)
        self.tools = build_workspace_tools(self.store)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_schema_v3_migrated(self):
        self.assertEqual(CURRENT_SCHEMA_VERSION, 3)
        conn = sqlite3.connect(self.db_path)
        versions = [r[0] for r in conn.execute("SELECT version FROM schema_version ORDER BY version").fetchall()]
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        conn.close()
        self.assertEqual(versions, [1, 2, 3])
        self.assertIn("people", tables)

    def test_seeded_people_cover_all_roles_minor_and_withdrawn(self):
        all_people = self.store.list_people()
        roles = {p.role for p in all_people}
        self.assertEqual(roles, {PersonRole.CLIENT, PersonRole.GUEST, PersonRole.VENDOR_CONTACT})

        minors = [p for p in all_people if p.is_minor]
        self.assertEqual(len(minors), 1)
        aria = minors[0]
        self.assertEqual(aria.name, "Aria Kapoor")
        self.assertEqual(aria.guardian_id, "per_kapoor_sunita")
        self.assertEqual(aria.guardian_name, "Sunita Kapoor")
        self.assertIsNotNone(aria.guardian_contact)

        withdrawn = [p for p in all_people if p.is_withdrawn]
        self.assertEqual(len(withdrawn), 1)
        self.assertEqual(withdrawn[0].id, "per_guest_kabir")

    def test_list_people_filters(self):
        active_mehta = self.store.list_people(event_id="evt_mehta_wedding", include_withdrawn=False)
        self.assertTrue(all(p.event_id == "evt_mehta_wedding" for p in active_mehta))
        self.assertNotIn("per_guest_kabir", [p.id for p in active_mehta])

        vendor_contacts = self.store.list_people(role=PersonRole.VENDOR_CONTACT.value)
        self.assertEqual(len(vendor_contacts), 2)
        self.assertTrue(all(p.vendor_id is not None for p in vendor_contacts))

    def test_create_update_withdraw_and_delete_person(self):
        created = self.store.create_person(Person(
            name="Ananya Iyer",
            role=PersonRole.GUEST,
            event_id="evt_mehta_wedding",
            email="ananya.iyer@example.com",
            phone="+91 98100 77777",
            purpose="Dietary coordination",
            notice_version="v1.0",
            notice_given_at=datetime(2026, 3, 1, 10, 0),
            consent_source=ConsentSource.FORM,
            consent_given_at=datetime(2026, 3, 1, 10, 5),
        ))
        self.assertTrue(created.id.startswith("per_"))
        self.assertFalse(created.is_withdrawn)

        updated = self.store.update_person(created.id, {"purpose": "Seating and dietary coordination"})
        self.assertEqual(updated.purpose, "Seating and dietary coordination")

        withdrawn = self.store.withdraw_consent(created.id, withdrawn_at=datetime(2026, 3, 5, 12, 0))
        self.assertTrue(withdrawn.is_withdrawn)
        self.assertIsNotNone(withdrawn.withdrawn_at)

        self.assertTrue(self.store.delete_person(created.id))
        self.assertIsNone(self.store.get_person(created.id))

    def test_tools_hide_contact_details_after_withdrawal(self):
        self.assertEqual(self.tools["list_people"].risk, ToolRisk.READ_ONLY)
        self.assertEqual(self.tools["get_person"].risk, ToolRisk.READ_ONLY)

        # Default list_people excludes withdrawn people completely
        default_out = self.tools["list_people"].func(event_id="evt_mehta_wedding")
        self.assertNotIn("Kabir Sharma", default_out)
        self.assertNotIn("kabir.sharma@example.com", default_out)

        # include_withdrawn=True shows audit presence but redacts contact PII
        withdrawn_out = self.tools["list_people"].func(
            event_id="evt_mehta_wedding",
            include_withdrawn=True,
        )
        self.assertIn("Kabir Sharma", withdrawn_out)
        self.assertIn("WITHDRAWN", withdrawn_out)
        self.assertNotIn("kabir.sharma@example.com", withdrawn_out)
        self.assertNotIn("+91 98201 55509", withdrawn_out)

        # get_person on withdrawn record redacts contact fields
        detail = self.tools["get_person"].func(person_id="per_guest_kabir")
        self.assertIn("REDACTED", detail)
        self.assertNotIn("kabir.sharma@example.com", detail)
        self.assertNotIn("+91 98201 55509", detail)
        self.assertNotIn("Withdrew RSVP", detail)

        # Non-withdrawn minor shows guardian link
        minor_detail = self.tools["get_person"].func(person_id="per_guest_aria")
        self.assertIn("Minor: yes", minor_detail)
        self.assertIn("Sunita Kapoor", minor_detail)
        self.assertIn("per_kapoor_sunita", minor_detail)


if __name__ == "__main__":
    unittest.main()


def test_erasing_an_event_removes_its_guests_but_keeps_vendor_contacts(tmp_path):
    store = WorkspaceStore(str(tmp_path / "erase.db"))
    event = store.create_event(Event(title="Mehta Wedding", event_type="wedding"))
    guest = store.create_person(Person(name="Aria Kapoor", role=PersonRole.GUEST, event_id=event.id,
                                       phone="98765 43210", is_minor=True))
    contact = store.create_person(Person(name="Dev Sharma", role=PersonRole.VENDOR_CONTACT, event_id=event.id))

    assert store.erase_event(event.id)["people"] == 1
    assert store.get_person(guest.id) is None
    assert store.get_person(contact.id).event_id is None
