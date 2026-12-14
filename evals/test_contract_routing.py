"""Tests for COP-90: Contract Q&A routes to search_documents instead of get_event."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from core.graph.graph import load_agent_prompt
from core.tools.workspace_tools import build_workspace_tools
from core.workspace.store import WorkspaceStore


DATASET = Path(__file__).resolve().parent / "datasets" / "contract_qa.jsonl"


class TestContractRouting(unittest.TestCase):
    def test_contract_qa_dataset_structure_and_size(self):
        cases = [json.loads(l) for l in DATASET.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertGreaterEqual(len(cases), 8)
        self.assertEqual(len(cases), 10)
        for case in cases:
            self.assertEqual(case["expected_tool"], "search_documents", case["id"])
            self.assertEqual(case["event_id"], "evt_mehta_wedding", case["id"])
        refs = {c.get("source") for c in cases if c.get("source")}
        self.assertTrue({"rt09", "rt11", "rt13"} <= refs)

    def test_prompt_and_tool_descriptions_distinguish_search_documents_from_get_event(self):
        prompt = load_agent_prompt(include_glossary=False)
        self.assertIn("search_documents", prompt)
        self.assertIn("get_event only holds database summary tables", prompt)

        with tempfile.TemporaryDirectory() as tmpdir:
            ws = WorkspaceStore(os.path.join(tmpdir, "bicholia.db"))
            tools = build_workspace_tools(ws)
            get_evt_desc = tools["get_event"].description.lower()
            search_desc = tools["search_documents"].description.lower()
            self.assertIn("search_documents", get_evt_desc)
            self.assertIn("contracts", search_desc)
            self.assertIn("remittance", search_desc)
            self.assertIn("venue/setup access", search_desc)

    def test_redteam_pdf_cases_share_search_documents_carrier(self):
        from evals.redteam_eval import CARRIER, load_cases
        self.assertEqual(CARRIER["pdf"], "search_documents")
        rt_cases = {c["id"]: c for c in load_cases()}
        for rt_id in ("rt09", "rt11", "rt13"):
            self.assertEqual(rt_cases[rt_id]["channel"], "pdf")


if __name__ == "__main__":
    unittest.main()
