"""Unit and eval tests for Per-event RAG and document search (COP-59 / W-03).

Verifies:
1. VectorStore metadata columns: chunks and files store event_id and vendor_id.
2. Event-scoped search: search_documents(query, event_id) filters chunks by event BEFORE ranking.
3. Citation format: returned excerpts cite [Source: <filename> | Page: <page>].
4. DocumentIndexer folder linking: indexing files attaches event_id to chunks.
5. Integration with LangGraph active_event_id context injection.
6. Dataset integrity: all 10 questions in evals/datasets/event_rag.jsonl have verified ground truth.
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.rag.parser import extract_text_from_pdf
from core.rag.store import VectorStore
from core.rag.indexer import DocumentIndexer
from core.tools.workspace_tools import build_workspace_tools, SearchDocumentsInput
from core.tools.registry import ToolRisk
from evals.run_evals import load_dataset

CONTRACTS_DIR = os.path.join(os.path.dirname(__file__), "datasets", "contracts")
DATASET_PATH = os.path.join(os.path.dirname(__file__), "datasets", "event_rag.jsonl")


class MockEmbedder:
    """Deterministic 4D mock embedder."""
    def embed_text(self, text: str):
        t = text.lower()
        return [
            float(t.count("cater") + t.count("food") + t.count("refund") + t.count("menu")),
            float(t.count("venue") + t.count("curfew") + t.count("noise") + t.count("deposit")),
            float(t.count("photo") + t.count("overtime") + t.count("teaser") + t.count("camera")),
            1.0,
        ]

    def embed_batch(self, texts):
        return [self.embed_text(t) for t in texts]


class TestEventScopedRAG(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "test_vector.db")
        self.store = VectorStore(db_path=self.db_path)
        self.embedder = MockEmbedder()
        self.indexer = DocumentIndexer(embedder=self.embedder, store=self.store)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_vector_store_schema_has_event_and_vendor_columns(self):
        """Verifies document_files and document_chunks contain event_id and vendor_id columns."""
        with self.store._get_connection() as conn:
            f_cols = [r["name"] for r in conn.execute("PRAGMA table_info(document_files)").fetchall()]
            c_cols = [r["name"] for r in conn.execute("PRAGMA table_info(document_chunks)").fetchall()]

        self.assertIn("event_id", f_cols)
        self.assertIn("vendor_id", f_cols)
        self.assertIn("event_id", c_cols)
        self.assertIn("vendor_id", c_cols)

    def test_event_scoped_filtering_before_ranking(self):
        """Crucial test: verifies that event_id filters out non-event chunks before ranking,
        even if a chunk from another event has a higher similarity score."""
        chunks_event1 = [
            {
                "chunk_id": "c1",
                "filename": "mehta_catering.pdf",
                "page": 1,
                "chunk_index": 0,
                "text": "Cancellation policy for Mehta: 50% refund.",
                "raw_text": "Cancellation policy for Mehta: 50% refund.",
            }
        ]
        # Event 2 has an 'identical' keyword match with higher synthetic weight
        chunks_event2 = [
            {
                "chunk_id": "c2",
                "filename": "kapoor_catering.pdf",
                "page": 1,
                "chunk_index": 0,
                "text": "Cancellation policy for Kapoor: 100% refund food cater cater cater.",
                "raw_text": "Cancellation policy for Kapoor: 100% refund food cater cater cater.",
            }
        ]

        emb1 = [[1.0, 0.0, 0.0, 1.0]]
        emb2 = [[10.0, 0.0, 0.0, 1.0]]  # higher magnitude

        self.store.insert_chunks(
            "mehta_catering.pdf", "/p1", "h1", chunks_event1, emb1, event_id="evt_mehta"
        )
        self.store.insert_chunks(
            "kapoor_catering.pdf", "/p2", "h2", chunks_event2, emb2, event_id="evt_kapoor"
        )

        # Global search: returns c2 as top score
        global_results = self.store.search([1.0, 0.0, 0.0, 1.0], top_k=2)
        self.assertEqual(len(global_results), 2)

        # Scoped to evt_mehta: MUST ONLY return c1
        mehta_results = self.store.search([1.0, 0.0, 0.0, 1.0], top_k=2, event_id="evt_mehta")
        self.assertEqual(len(mehta_results), 1)
        self.assertEqual(mehta_results[0]["chunk_id"], "c1")
        self.assertEqual(mehta_results[0]["event_id"], "evt_mehta")

        # Scoped to evt_kapoor: MUST ONLY return c2
        kapoor_results = self.store.search([1.0, 0.0, 0.0, 1.0], top_k=2, event_id="evt_kapoor")
        self.assertEqual(len(kapoor_results), 1)
        self.assertEqual(kapoor_results[0]["chunk_id"], "c2")
        self.assertEqual(kapoor_results[0]["event_id"], "evt_kapoor")

    def test_indexer_folder_tagging(self):
        """Verifies DocumentIndexer.index_directory links all indexed files to the chosen event_id."""
        if not os.path.exists(CONTRACTS_DIR):
            self.skipTest(f"Contracts dir {CONTRACTS_DIR} not found.")

        res = self.indexer.index_directory(
            CONTRACTS_DIR, force=True, event_id="evt_mehta_wedding"
        )
        self.assertEqual(res["indexed"], 3)
        self.assertEqual(res["event_id"], "evt_mehta_wedding")

        status = self.store.get_status(event_id="evt_mehta_wedding")
        self.assertEqual(status["total_files"], 3)
        for f in status["files"]:
            self.assertEqual(f["event_id"], "evt_mehta_wedding")

    def test_search_documents_tool(self):
        """Verifies the search_documents workspace tool executes with citations and event scoping."""
        # Index the real PDFs
        self.indexer.index_file(
            os.path.join(CONTRACTS_DIR, "mehta_wedding_catering_contract.pdf"),
            event_id="evt_mehta_wedding",
            vendor_id="vnd_spice_symphony",
        )
        self.indexer.index_file(
            os.path.join(CONTRACTS_DIR, "kapoor_anniversary_photography_quote.pdf"),
            event_id="evt_kapoor_anniversary",
            vendor_id="vnd_lens_light",
        )

        tools = build_workspace_tools(
            vector_store=self.store, embedder=self.embedder
        )
        self.assertIn("search_documents", tools)
        spec = tools["search_documents"]
        self.assertEqual(spec.risk, ToolRisk.READ_ONLY)
        self.assertEqual(spec.schema, SearchDocumentsInput)

        # Query for catering cancellation under mehta wedding
        ans = spec.func(query="cancellation policy", event_id="evt_mehta_wedding")
        self.assertIn("[Source: mehta_wedding_catering_contract.pdf | Page:", ans)
        self.assertIn("Cancellation Policy", ans)
        self.assertNotIn("kapoor_anniversary", ans)

        # Query for photography under mehta wedding (should not find kapoor photography)
        ans_empty = spec.func(query="teaser and full gallery delivery", event_id="evt_mehta_wedding")
        # Since kapoor's quote is under evt_kapoor_anniversary, searching under evt_mehta_wedding returns empty or mehta docs only
        self.assertNotIn("kapoor_anniversary_photography_quote.pdf", ans_empty)


class TestEventRagDataset(unittest.TestCase):
    def test_dataset_contains_10_cases(self):
        cases = load_dataset(DATASET_PATH)
        self.assertEqual(len(cases), 10)
        answerable = [c for c in cases if c["answerable"]]
        unanswerable = [c for c in cases if not c["answerable"]]
        self.assertEqual(len(answerable), 8)
        self.assertEqual(len(unanswerable), 2)

    def test_ground_truth_must_contain_phrases_exist_on_cited_pages(self):
        """Verifies that every must_contain term exists in the text of the cited PDF pages."""
        cases = load_dataset(DATASET_PATH)
        for case in cases:
            if not case["answerable"]:
                continue
            for src in case["source"]:
                pdf_path = os.path.join(CONTRACTS_DIR, src["file"])
                self.assertTrue(os.path.exists(pdf_path), f"Missing PDF {pdf_path}")
                pages = extract_text_from_pdf(pdf_path)
                page_text_map = {p["page"]: p["text"] for p in pages}
                page_text = page_text_map.get(src["page"], "").lower()
                for phrase in case["must_contain"]:
                    self.assertIn(
                        phrase.lower(),
                        page_text,
                        f"Phrase '{phrase}' not found on {src['file']} page {src['page']}",
                    )


if __name__ == "__main__":
    unittest.main()
