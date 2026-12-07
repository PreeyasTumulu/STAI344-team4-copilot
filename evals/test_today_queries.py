"""Unit tests for Today dashboard workspace query layer (COP-85)."""
import json
import os
import shutil
import tempfile
import unittest
from datetime import date, datetime, time, timedelta, timezone

from core.integrations.gmail_inbox import EmailExtraction, GmailInbox
from core.integrations.google_calendar import GoogleCalendar
from core.workspace.models import Event, EventStatus, TimelineItem
from core.workspace.store import WorkspaceStore
from core.workspace.today import (
    event_countdowns,
    open_tasks,
    payments_due,
    today_agenda,
    today_snapshot,
    vendors_awaiting_reply,
)
from scripts.seed_workspace import seed_workspace


class TestTodayQueries(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.empty_db = os.path.join(self.test_dir, "empty.db")
        self.empty_store = WorkspaceStore(self.empty_db)

        self.seeded_db = os.path.join(self.test_dir, "seeded.db")
        self.seeded_store = seed_workspace(self.seeded_db)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_empty_workspace_returns_empty_lists(self):
        """Fresh DB without cal_entries or emails tables returns empty plain lists without error."""
        self.assertEqual(today_agenda(self.empty_store), [])
        self.assertEqual(payments_due(self.empty_store, days=7), [])
        self.assertEqual(vendors_awaiting_reply(self.empty_store), [])
        self.assertEqual(event_countdowns(self.empty_store), [])
        self.assertEqual(open_tasks(self.empty_store), [])

        snap = today_snapshot(self.empty_store)
        self.assertEqual(snap, {
            "agenda": [],
            "payments_due": [],
            "vendor_replies": [],
            "countdowns": [],
            "tasks": [],
        })

    def test_event_countdowns_and_filtering(self):
        all_cd = event_countdowns(self.seeded_store)
        self.assertEqual(len(all_cd), 3)
        self.assertEqual(all_cd[0]["event_id"], "evt_kapoor_50th")  # 12 days < 20 < 45
        self.assertEqual([c["days_left"] for c in all_cd], sorted(c["days_left"] for c in all_cd))

        # Event filter
        mehta_cd = event_countdowns(self.seeded_store, event_id="evt_mehta_wedding")
        self.assertEqual(len(mehta_cd), 1)
        self.assertEqual(mehta_cd[0]["title"], "Mehta Royal Wedding")

        # Completed or past events excluded
        self.seeded_store.update_event("evt_kapoor_50th", {"status": EventStatus.DONE})
        after_done = event_countdowns(self.seeded_store)
        self.assertEqual(len(after_done), 2)

    def test_payments_due_and_event_filter(self):
        due_7 = payments_due(self.seeded_store, days=7)
        # Seeded payments due within 7 days: evt_mehta_wedding (7d, 100k) and evt_nexus_gala (5d, 150k)
        self.assertEqual(len(due_7), 2)
        self.assertTrue(all(p["status"] != "paid" for p in due_7))

        mehta_only = payments_due(self.seeded_store, days=30, event_id="evt_mehta_wedding")
        self.assertEqual(len(mehta_only), 2)
        self.assertTrue(all(p["event_id"] == "evt_mehta_wedding" for p in mehta_only))

        empty_event = payments_due(self.seeded_store, days=30, event_id="evt_nonexistent")
        self.assertEqual(empty_event, [])

    def test_open_tasks_and_event_filter(self):
        all_open = open_tasks(self.seeded_store)
        self.assertGreaterEqual(len(all_open), 5)
        self.assertTrue(all("task_id" in t and "event_title" in t for t in all_open))

        nexus_tasks = open_tasks(self.seeded_store, event_id="evt_nexus_gala")
        self.assertEqual(len(nexus_tasks), 2)
        self.assertTrue(all(t["event_id"] == "evt_nexus_gala" for t in nexus_tasks))

    def test_today_agenda_combines_calendar_and_timeline(self):
        today = date.today()
        # Create an event happening today with a timeline item
        today_evt = self.seeded_store.create_event(Event(
            id="evt_today_demo",
            title="Today Showcase",
            event_date=today,
            venue="Taj Palace",
            status=EventStatus.IN_PROGRESS,
        ))
        self.seeded_store.create_timeline_item(TimelineItem(
            id="tl_today_1",
            event_id=today_evt.id,
            time="16:00",
            title="Vendor load-in",
            vendor_id="ven_rosa_florals",
            call_time="15:00",
        ))

        # Add a Google Calendar entry on today's date linked to evt_mehta_wedding
        GoogleCalendar(self.seeded_store)  # ensures cal_entries table
        now_local = datetime.combine(today, time(10, 30)).astimezone()
        end_local = now_local + timedelta(hours=1)
        with self.seeded_store._get_connection() as conn:
            conn.execute(
                """INSERT INTO cal_entries (google_id, title, start_utc, end_utc, all_day, location, event_id, synced_at)
                   VALUES (?, ?, ?, ?, 0, ?, ?, ?)""",
                (
                    "gcal_1", "Client tasting",
                    now_local.astimezone(timezone.utc).isoformat(),
                    end_local.astimezone(timezone.utc).isoformat(),
                    "Fairmont", "evt_mehta_wedding", now_local.isoformat(),
                ),
            )

        agenda = today_agenda(self.seeded_store, for_date=today)
        self.assertEqual(len(agenda), 2)
        self.assertEqual([a["source"] for a in agenda], ["calendar", "timeline"])
        self.assertEqual(agenda[0]["title"], "Client tasting")
        self.assertEqual(agenda[1]["title"], "Vendor load-in")
        self.assertEqual(agenda[1]["call_time"], "15:00")
        self.assertEqual(agenda[1]["vendor_name"], "Rosa Florals & Decor")

        # Filter by event_id
        mehta_agenda = today_agenda(self.seeded_store, event_id="evt_mehta_wedding", for_date=today)
        self.assertEqual(len(mehta_agenda), 1)
        self.assertEqual(mehta_agenda[0]["source"], "calendar")

        today_evt_agenda = today_agenda(self.seeded_store, event_id=today_evt.id, for_date=today)
        self.assertEqual(len(today_evt_agenda), 1)
        self.assertEqual(today_evt_agenda[0]["source"], "timeline")

    def test_vendors_awaiting_reply_reads_gmail_table(self):
        GmailInbox(self.seeded_store)  # ensures emails table
        ex_need = EmailExtraction(
            intent="quote",
            event_id="evt_mehta_wedding",
            amounts=[600000.0],
            due_dates=[],
            summary="Royal Feast sent catering quote.",
            needs_reply=True,
        ).model_dump_json()
        ex_done = EmailExtraction(
            intent="confirmation",
            event_id="evt_nexus_gala",
            amounts=[],
            due_dates=[],
            summary="Confirmed.",
            needs_reply=False,
        ).model_dump_json()

        with self.seeded_store._get_connection() as conn:
            conn.execute(
                """INSERT INTO emails (gmail_id, thread_id, vendor_id, inbound, sender, subject, received_utc, body, extraction, event_id)
                   VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?)""",
                ("gm1", "th1", "ven_royal_caterers", "manjit@royalfeast.in", "Mehta Menu Quote",
                 "2026-12-06T10:00:00+00:00", "Quote attached", ex_need, "evt_mehta_wedding"),
            )
            conn.execute(
                """INSERT INTO emails (gmail_id, thread_id, vendor_id, inbound, sender, subject, received_utc, body, extraction, event_id)
                   VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?)""",
                ("gm2", "th2", "ven_oberoi", "banquets@oberoihotels.com", "Room Hold Confirmed",
                 "2026-12-06T11:00:00+00:00", "All set", ex_done, "evt_nexus_gala"),
            )

        replies = vendors_awaiting_reply(self.seeded_store)
        self.assertEqual(len(replies), 1)
        self.assertEqual(replies[0]["vendor_name"], "Royal Feast Catering")
        self.assertEqual(replies[0]["event_id"], "evt_mehta_wedding")

        # Event filter
        self.assertEqual(len(vendors_awaiting_reply(self.seeded_store, event_id="evt_mehta_wedding")), 1)
        self.assertEqual(vendors_awaiting_reply(self.seeded_store, event_id="evt_nexus_gala"), [])


if __name__ == "__main__":
    unittest.main()
