"""Unit tests for COP-116: Name/ID resolution with ambiguous/unknown disambiguation."""
import os
import tempfile
import unittest

import pytest

from core.tools.workspace_tools import build_workspace_tools
from core.workspace.models import AssignmentStatus
from core.workspace.resolve import resolve_assignment, resolve_event, resolve_vendor
from scripts.seed_workspace import seed_workspace


class TestNameResolution(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmpdir.name, "test_resolve.db")
        self.store = seed_workspace(self.db_path)
        self.tools = build_workspace_tools(self.store)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_resolve_vendor_exact_substring_fuzzy_and_ambiguous(self):
        # Exact ID
        v, err = resolve_vendor(self.store, "ven_rosa_florals")
        self.assertIsNone(err)
        self.assertEqual(v.id, "ven_rosa_florals")

        # Substring / common short name
        v, err = resolve_vendor(self.store, "Rosa Florals")
        self.assertIsNone(err)
        self.assertEqual(v.id, "ven_rosa_florals")

        # Typo / fuzzy name
        v, err = resolve_vendor(self.store, "Rosaa Florls")
        self.assertIsNone(err)
        self.assertEqual(v.id, "ven_rosa_florals")

        # Ambiguous ("Royal" matches Royal Feast Catering AND The Royal Paperie Co)
        v, err = resolve_vendor(self.store, "Royal")
        self.assertIsNone(v)
        self.assertIn("Which one?", err)
        self.assertIn("Royal Feast Catering", err)
        self.assertIn("The Royal Paperie Co", err)

        # Unknown
        v, err = resolve_vendor(self.store, "Completely Unknown XYZ")
        self.assertIsNone(v)
        self.assertIn("Which one", err)

    def test_resolve_event_and_assignment(self):
        e, err = resolve_event(self.store, "Mehta Wedding")
        self.assertIsNone(err)
        self.assertEqual(e.id, "evt_mehta_wedding")

        # Ambiguous assignment ("Royal" matches Royal Feast Catering on Mehta, or multiple if ambiguous)
        asg, err = resolve_assignment(self.store, "Fairmont Palace Jaipur", event_id="evt_mehta_wedding")
        self.assertIsNone(err)
        self.assertEqual(asg.vendor_id, "ven_fairmont")

        # Ambiguous vendor across assignments when searching all events ("Cater" matches Royal Feast + Gourmet Kraft)
        asg, err = resolve_assignment(self.store, "Cater")
        self.assertIsNone(asg)
        self.assertIn("Which one?", err)

    def test_tools_accept_names_and_disambiguate(self):
        # get_event by title
        evt_out = self.tools["get_event"].func(event_id="Mehta Wedding")
        self.assertIn("Mehta Royal Wedding (evt_mehta_wedding)", evt_out)

        # assign_vendor by event title/slug and vendor name
        out = self.tools["assign_vendor"].func(
            event_id="Kapoor 50th",
            vendor_id="DJ Aqeel",
            role="After Party",
            contracted_amount=95000.0,
        )
        self.assertIn("Successfully assigned DJ Aqeel Entertainment to Sunita's Golden Jubilee Birthday", out)

        # assign_vendor with ambiguous vendor asks "Which one?"
        amb = self.tools["assign_vendor"].func(event_id="Mehta Wedding", vendor_id="Royal")
        self.assertIn("Which one?", amb)

        # update_assignment_status accepts vendor name directly
        upd = self.tools["update_assignment_status"].func(
            assignment_id="Stories by Joseph Radhik",
            status="confirmed",
        )
        self.assertIn("updated to confirmed", upd)
        self.assertEqual(self.store.get_assignment("asg_mehta_photo").status, AssignmentStatus.CONFIRMED)

        # add_timeline_item & list_timeline resolve vendor names cleanly
        tl_add = self.tools["add_timeline_item"].func(
            event_id="Mehta Wedding",
            time="16:30",
            title="Sound check",
            vendor_id="DJ Aqeel",
            call_time="15:00",
        )
        self.assertIn("Added timeline item", tl_add)

        tl_list = self.tools["list_timeline"].func(event_id="Mehta Wedding", vendor_id="DJ Aqeel")
        self.assertIn("Sound check", tl_list)


if __name__ == "__main__":
    unittest.main()


@pytest.mark.parametrize("kind, typed", [("event", "Kapoor Wedding"), ("event", "Sharma Wedding"),
                                         ("vendor", "Royal Florals"), ("vendor", "Rosa Catering")])
def test_a_near_miss_asks_instead_of_picking_another_record(tmp_path, kind, typed):
    store = seed_workspace(str(tmp_path / "near.db"))
    found, err = (resolve_event if kind == "event" else resolve_vendor)(store, typed, strict=True)
    assert found is None and "Which one" in err

    tool = build_workspace_tools(store)["assign_vendor"]
    args = {"event_id": "evt_mehta_wedding", "vendor_id": "ven_rosa_florals", f"{kind}_id": typed}
    assert tool.resolve(args)[2] == err


def test_the_confirmation_names_what_was_matched(tmp_path):
    store = seed_workspace(str(tmp_path / "match.db"))
    args, matched, err = build_workspace_tools(store)["assign_vendor"].resolve(
        {"event_id": "evt_mehta_wedding", "vendor_id": "Rosa Florals"})
    assert err is None and args["vendor_id"] == "ven_rosa_florals"
    assert matched["vendor_id"] == "Rosa Florals & Decor [ven_rosa_florals]"
