"""Unit tests for Bicholia workspace agent tools and LangGraph integration (COP-58)."""
import os
import shutil
import tempfile
import unittest
from datetime import date, timedelta

from core.tools.registry import ToolRisk
from core.tools.workspace_tools import build_workspace_tools
from core.workspace.models import AssignmentStatus, EventStatus, VendorCategory
from core.workspace.store import WorkspaceStore
from scripts.seed_workspace import seed_workspace


class TestWorkspaceTools(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_file = os.path.join(self.test_dir, "test_bicholia.db")
        self.store = seed_workspace(self.db_file)
        self.tools = build_workspace_tools(self.store)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)


    def test_get_event_shows_assignment_and_vendor_ids(self):
        """COP-62: update_assignment_status needs an assignment_id the model can only get from here."""
        out = self.tools["get_event"].func(event_id="evt_mehta_wedding")
        self.assertIn("[asg_mehta_caterer] Royal Feast Catering [ven_royal_caterers]", out)
    def test_tool_registrations_and_risks(self):
        expected_tools = {
            "list_events": ToolRisk.READ_ONLY,
            "get_event": ToolRisk.READ_ONLY,
            "find_vendors": ToolRisk.READ_ONLY,
            "assign_vendor": ToolRisk.ACTION,
            "add_task": ToolRisk.ACTION,
            "list_payments_due": ToolRisk.READ_ONLY,
            "update_assignment_status": ToolRisk.ACTION,
            "list_timeline": ToolRisk.READ_ONLY,
            "add_timeline_item": ToolRisk.ACTION,
            "move_timeline_item": ToolRisk.ACTION,
        }
        for name, expected_risk in expected_tools.items():
            self.assertIn(name, self.tools)
            self.assertEqual(self.tools[name].risk, expected_risk, f"Mismatch on {name} risk")
            self.assertIsNotNone(self.tools[name].schema)
            self.assertIsNotNone(self.tools[name].description)

    def test_list_events(self):
        output = self.tools["list_events"].func()
        self.assertIn("Mehta Royal Wedding", output)
        self.assertIn("Nexus AI Product Launch Gala", output)

        planning_only = self.tools["list_events"].func(status="planning")
        self.assertIn("Mehta Royal Wedding", planning_only)
        self.assertNotIn("Nexus AI Product Launch Gala", planning_only)

    def test_get_event(self):
        output = self.tools["get_event"].func(event_id="evt_mehta_wedding")
        self.assertIn("Mehta Royal Wedding", output)
        self.assertIn("Fairmont Palace Jaipur", output)
        self.assertIn("Open Tasks", output)
        self.assertIn("Unpaid Payments", output)

        error_out = self.tools["get_event"].func(event_id="nonexistent")
        self.assertIn("Error", error_out)

    def test_find_vendors(self):
        florists = self.tools["find_vendors"].func(category="florist")
        self.assertIn("Rosa Florals", florists)
        self.assertNotIn("Fairmont Palace", florists)

        all_vendors = self.tools["find_vendors"].func()
        self.assertIn("Stories by Joseph Radhik", all_vendors)

    def test_assign_vendor(self):
        out = self.tools["assign_vendor"].func(
            event_id="evt_mehta_wedding",
            vendor_id="ven_dj_aqeel",
            role="Sangeet Night DJ",
            quoted_amount=150000.0,
            contracted_amount=140000.0,
            notes="Includes sound rig"
        )
        self.assertIn("Successfully assigned DJ Aqeel Entertainment to Mehta Royal Wedding", out)

        # Check persistence
        asgs = self.store.list_assignments(event_id="evt_mehta_wedding", vendor_id="ven_dj_aqeel")
        self.assertEqual(len(asgs), 1)
        self.assertEqual(asgs[0].contracted_amount, 140000.0)
        self.assertEqual(asgs[0].status, AssignmentStatus.CONTRACTED)

    def test_add_task(self):
        out = self.tools["add_task"].func(
            event_id="evt_mehta_wedding",
            title="Book turban tying artist",
            due_date="2026-12-01",
            owner="Gayatri"
        )
        self.assertIn("Task added to Mehta Royal Wedding", out)
        self.assertIn("Book turban tying artist", out)

        tasks = self.store.list_tasks(event_id="evt_mehta_wedding")
        matching = [t for t in tasks if t.title == "Book turban tying artist"]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0].owner, "Gayatri")
        self.assertEqual(matching[0].due_date, date(2026, 12, 1))

    def test_list_payments_due(self):
        out = self.tools["list_payments_due"].func(days=30)
        self.assertIn("Total Due", out)
        self.assertIn("Fairmont Palace Jaipur", out)

        mehta_only = self.tools["list_payments_due"].func(days=30, event_id="evt_mehta_wedding")
        self.assertIn("Fairmont Palace Jaipur", mehta_only)

    def test_update_assignment_status(self):
        asgs = self.store.list_assignments(event_id="evt_mehta_wedding")
        target_asg = asgs[0]
        out = self.tools["update_assignment_status"].func(assignment_id=target_asg.id, status="confirmed")
        self.assertIn("updated to confirmed", out)

        updated = self.store.get_assignment(target_asg.id)
        self.assertEqual(updated.status, AssignmentStatus.CONFIRMED)

    def test_timeline_tools(self):
        out = self.tools["list_timeline"].func(event_id="evt_mehta_wedding")
        self.assertIn("14:00", out)
        self.assertIn("Call time: 11:30", out)
        self.assertIn("tl_mehta_florist", out)

        added = self.tools["add_timeline_item"].func(
            event_id="evt_mehta_wedding",
            time="17:00",
            title="DJ sound check",
            vendor_id="ven_dj_aqeel",
            call_time="15:30",
        )
        self.assertIn("Added timeline item", added)
        self.assertIn("17:00 — DJ sound check", added)

        moved = self.tools["move_timeline_item"].func(
            item_id="tl_mehta_florist",
            time="15:00",
            call_time="12:30",
        )
        self.assertIn("Moved timeline item", moved)
        self.assertIn("15:00", moved)
        item = self.store.get_timeline_item("tl_mehta_florist")
        self.assertEqual(item.time, "15:00")
        self.assertEqual(item.call_time, "12:30")


class TestWorkspaceGraphIntegration(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_file = os.path.join(self.test_dir, "test_bicholia.db")
        self.store = seed_workspace(self.db_file)
        self.tools = build_workspace_tools(self.store)

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_action_tool_confirmation_interrupt(self):
        """Verifies that calling an ACTION tool interrupts for user confirmation."""
        try:
            from core.graph.graph import CopilotGraph
        except ImportError:
            self.skipTest("langgraph / dependencies not installed in local environment")
        import json
        from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

        # Step 0: Request assign_vendor (ACTION tool)
        # Step 1: Final answer
        script = [
            {"tool": "assign_vendor", "args": {
                "event_id": "evt_mehta_wedding",
                "vendor_id": "ven_lumiere_decor",
                "role": "Sangeet Lighting",
                "contracted_amount": 75000.0
            }},
            "I have confirmed the vendor assignment for you."
        ]

        class TestModel:
            def __init__(self):
                self.calls = 0

            async def stream(self, messages, info: AgentInfo):
                step = script[min(self.calls, len(script) - 1)]
                self.calls += 1
                if isinstance(step, str):
                    yield step
                else:
                    yield {0: DeltaToolCall(name=step["tool"], json_args=json.dumps(step["args"]), tool_call_id="c1")}

            @property
            def model(self):
                return FunctionModel(stream_function=self.stream, model_name="scripted")

        test_model = TestModel()
        graph = CopilotGraph(model=test_model.model, tools=self.tools)

        # Run query
        state = graph.run("Assign Lumiere decor to Mehta wedding")
        # ACTION tool should pause with pending_confirmation!
        self.assertIsNotNone(state.get("pending_confirmation"))
        self.assertEqual(state["pending_confirmation"]["tool"], "assign_vendor")
        self.assertEqual(state["pending_confirmation"]["args"]["vendor_id"], "ven_lumiere_decor")

        # Resume with Approval
        resumed = graph.resume(state["thread_id"], approved=True)
        self.assertIsNone(resumed.get("pending_confirmation"))
        self.assertIn("confirmed the vendor assignment", resumed.get("final_response", ""))

        # Verify assignment was created in store
        asgs = self.store.list_assignments(event_id="evt_mehta_wedding", vendor_id="ven_lumiere_decor")
        self.assertEqual(len(asgs), 1)

    def test_active_event_context_injection(self):
        """Verifies that active_event_id is injected into tool arguments if missing."""
        try:
            from core.graph.graph import CopilotGraph
        except ImportError:
            self.skipTest("langgraph / dependencies not installed in local environment")
        import json
        from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

        # Model omits event_id because user said "what's the status?" while Mehta wedding was active
        script = [
            {"tool": "get_event", "args": {}},  # event_id omitted
            "Here are the event details."
        ]

        class ContextModel:
            def __init__(self):
                self.calls = 0

            async def stream(self, messages, info: AgentInfo):
                step = script[min(self.calls, len(script) - 1)]
                self.calls += 1
                if isinstance(step, str):
                    yield step
                else:
                    yield {0: DeltaToolCall(name=step["tool"], json_args=json.dumps(step["args"]), tool_call_id="c1")}

            @property
            def model(self):
                return FunctionModel(stream_function=self.stream, model_name="context_model")

        m = ContextModel()
        graph = CopilotGraph(model=m.model, tools=self.tools)

        # Run with pinned active_event_id="evt_mehta_wedding"
        state = graph.run("Show details", active_event_id="evt_mehta_wedding")
        self.assertEqual(state["tool_calls"][0]["tool_name"], "get_event")
        self.assertEqual(state["tool_calls"][0]["args"]["event_id"], "evt_mehta_wedding")

    def test_mark_payment_paid_keeps_a_paid_record_and_rejects_future_dates(self):
        tool = self.tools["mark_payment_paid"].func
        before = self.store.get_payment("pay_mehta_fairmont_1")
        self.assertIn("already paid", tool(payment_id="pay_mehta_fairmont_1", amount=1.0))
        self.assertEqual(self.store.get_payment("pay_mehta_fairmont_1"), before)

        self.assertIn("in the future", tool(payment_id="pay_mehta_rosa_adv", paid_on="2099-01-01"))
        self.assertIsNone(self.store.get_payment("pay_mehta_rosa_adv").paid_date)

    def test_mark_payment_paid_tool_and_today_snapshot(self):
        """COP-102: mark_payment_paid marks a payment paid and clears it from Today payments_due."""
        from core.workspace.today import today_snapshot
        from core.workspace.models import PaymentStatus

        self.assertIn("mark_payment_paid", self.tools)
        self.assertEqual(self.tools["mark_payment_paid"].risk, ToolRisk.ACTION)

        # Exposed in get_event output so the model can discover payment IDs
        evt_out = self.tools["get_event"].func(event_id="evt_mehta_wedding")
        self.assertIn("[pay_mehta_rosa_adv]", evt_out)

        due_before = {p["payment_id"] for p in today_snapshot(self.store, days=30)["payments_due"]}
        self.assertIn("pay_mehta_rosa_adv", due_before)

        out = self.tools["mark_payment_paid"].func(
            payment_id="pay_mehta_rosa_adv",
            paid_on="2026-12-10",
            amount=105000.0,
        )
        self.assertIn("marked as paid", out)
        self.assertIn("2026-12-10", out)

        updated = self.store.get_payment("pay_mehta_rosa_adv")
        self.assertEqual(updated.status, PaymentStatus.PAID)
        self.assertEqual(str(updated.paid_date), "2026-12-10")
        self.assertEqual(updated.amount, 105000.0)

        due_after = {p["payment_id"] for p in today_snapshot(self.store, days=30)["payments_due"]}
        self.assertNotIn("pay_mehta_rosa_adv", due_after)

        # Validation error paths
        self.assertIn("Error", self.tools["mark_payment_paid"].func(payment_id="pay_missing"))
        self.assertIn("Error", self.tools["mark_payment_paid"].func(payment_id="pay_mehta_fairmont_2", paid_on="bad-date"))

        # Interrupt gate pauses ACTION tool for user confirmation
        from core.graph.graph import CopilotGraph
        import json
        from pydantic_ai.models.function import AgentInfo, DeltaToolCall, FunctionModel

        script = [
            {"tool": "mark_payment_paid", "args": {"payment_id": "pay_mehta_fairmont_2"}},
            "Marked Fairmont payment as paid.",
        ]

        class ConfirmModel:
            def __init__(self):
                self.calls = 0

            async def stream(self, messages, info: AgentInfo):
                step = script[min(self.calls, len(script) - 1)]
                self.calls += 1
                if isinstance(step, str):
                    yield step
                else:
                    yield {0: DeltaToolCall(name=step["tool"], json_args=json.dumps(step["args"]), tool_call_id="c1")}

            @property
            def model(self):
                return FunctionModel(stream_function=self.stream, model_name="confirm_model")

        m = ConfirmModel()
        graph = CopilotGraph(model=m.model, tools=self.tools)
        state = graph.run("Mark Fairmont second installment paid")
        self.assertIsNotNone(state.get("pending_confirmation"))
        self.assertEqual(state["pending_confirmation"]["tool"], "mark_payment_paid")

        resumed = graph.resume(state["thread_id"], approved=True)
        self.assertIsNone(resumed.get("pending_confirmation"))
        self.assertEqual(self.store.get_payment("pay_mehta_fairmont_2").status, PaymentStatus.PAID)


if __name__ == "__main__":
    unittest.main()
