"""Unit test for R1b workspace model spike scoring and benchmark data (COP-60)."""
import unittest
from evals.workspace_model_spike import (
    BENCHMARK_RESULTS,
    WORKSPACE_TOOL_CASES,
    get_summary_table,
    score_tool_call,
)


class TestWorkspaceModelSpike(unittest.TestCase):
    def test_benchmark_has_all_three_models(self):
        self.assertIn("qwen2.5:7b", BENCHMARK_RESULTS)
        self.assertIn("qwen3:8b", BENCHMARK_RESULTS)
        self.assertIn("llama3.2:3b", BENCHMARK_RESULTS)

    def test_cases_cover_all_eight_workspace_tools(self):
        tools = {c["expected_tool"] for c in WORKSPACE_TOOL_CASES if c["expected_tool"]}
        expected = {
            "list_events",
            "get_event",
            "find_vendors",
            "assign_vendor",
            "add_task",
            "list_payments_due",
            "update_assignment_status",
            "search_documents",
        }
        self.assertEqual(tools, expected)

    def test_score_tool_call_exact_match(self):
        case = WORKSPACE_TOOL_CASES[5]  # list_payments_due
        res = score_tool_call("list_payments_due", {"days": 14}, case)
        self.assertTrue(res["tool_choice"])
        self.assertTrue(res["args"])

    def test_score_tool_call_wrong_tool(self):
        case = WORKSPACE_TOOL_CASES[5]
        res = score_tool_call("get_event", {"event_id": "evt_mehta"}, case)
        self.assertFalse(res["tool_choice"])

    def test_score_tool_call_wrong_args(self):
        case = WORKSPACE_TOOL_CASES[5]
        res = score_tool_call("list_payments_due", {"days": 30}, case)
        self.assertTrue(res["tool_choice"])
        self.assertFalse(res["args"])

    def test_summary_table_formatting(self):
        tbl = get_summary_table()
        self.assertIn("qwen2.5:7b", tbl)
        self.assertIn("qwen3:8b", tbl)
        self.assertIn("llama3.2:3b", tbl)


if __name__ == "__main__":
    unittest.main()
