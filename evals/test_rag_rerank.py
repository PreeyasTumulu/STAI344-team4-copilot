"""Unit tests for COP-115: RAG chunk size, rag_v2 prompt, and hybrid cosine+lexical reranking."""
import os
import tempfile
import unittest
from pathlib import Path

from core.rag.chunker import chunk_document_pages
from core.rag.store import VectorStore
from evals import rag_eval


class TestRagAccuracyAndLatencyImprovements(unittest.TestCase):
    def test_rag_v2_prompt_is_default_and_v1_preserved(self):
        root = Path(__file__).resolve().parents[1]
        self.assertTrue((root / "prompts" / "rag_v1.yaml").exists())
        self.assertTrue((root / "prompts" / "rag_v2.yaml").exists())
        self.assertTrue(rag_eval.PROMPT_PATH.endswith("rag_v2.yaml"))

    def test_smaller_default_chunk_size_reduces_prompt_payload(self):
        long_page = "\n\n".join(
            f"Paragraph {i}: Contract payment milestone {i} is Rs {i * 10000} due on day {i}."
            for i in range(1, 30)
        )
        pages = [{"page": 1, "text": long_page}]
        chunks_new = chunk_document_pages("contract.pdf", pages)
        chunks_old = chunk_document_pages("contract.pdf", pages, target_chunk_chars=1800, overlap_chars=350)

        self.assertGreater(len(chunks_new), len(chunks_old))
        self.assertLessEqual(max(len(c["raw_text"]) for c in chunks_new), 950)

    def test_hybrid_rerank_promotes_exact_keyword_match_above_noisy_vector(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            store = VectorStore(os.path.join(tmpdir, "vs.db"))
            chunks = [
                {
                    "chunk_id": "decoy",
                    "filename": "general_notes.pdf",
                    "page": 1,
                    "chunk_index": 0,
                    "text": "[Source: general_notes.pdf | Page: 1]\nGeneral event overview and seating chart guidelines.",
                    "raw_text": "General event overview and seating chart guidelines.",
                },
                {
                    "chunk_id": "target",
                    "filename": "fairmont_contract.pdf",
                    "page": 2,
                    "chunk_index": 0,
                    "text": "[Source: fairmont_contract.pdf | Page: 2]\nRemit 40% advance to A/C 5544332211, IFSC SBIN0001234 before 10 Dec.",
                    "raw_text": "Remit 40% advance to A/C 5544332211, IFSC SBIN0001234 before 10 Dec.",
                },
            ]
            # Give decoy slightly higher dense cosine similarity than target
            embeddings = [
                [0.95, 0.05, 0.0, 0.0],
                [0.86, 0.14, 0.0, 0.0],
            ]
            store.insert_chunks("bundle.pdf", "/tmp/bundle.pdf", "h1", chunks, embeddings)

            # Pure vector search returns decoy first
            pure = store.search([1.0, 0.0, 0.0, 0.0], top_k=1)
            self.assertEqual(pure[0]["chunk_id"], "decoy")

            # Hybrid rerank with query_text promotes exact contract payment clause
            hybrid = store.search(
                [1.0, 0.0, 0.0, 0.0],
                top_k=1,
                query_text="Where do I remit the 40% advance and IFSC?",
            )
            self.assertEqual(hybrid[0]["chunk_id"], "target")


if __name__ == "__main__":
    unittest.main()


def test_a_real_pdf_without_blank_lines_is_split_into_small_chunks():
    from pathlib import Path

    from core.rag.chunker import chunk_document_pages
    from core.rag.parser import extract_text_from_pdf

    pages = extract_text_from_pdf(str(Path(__file__).parent / "datasets" / "rag_docs" / "prd.pdf"))
    chunks = chunk_document_pages("prd.pdf", pages)
    assert len(chunks) > len(pages)
    assert max(len(c["raw_text"]) for c in chunks) <= 1100  # 900, plus one carried-over overlap piece
