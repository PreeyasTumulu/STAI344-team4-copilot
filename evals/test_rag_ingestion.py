import os
import sys
import tempfile
try:
    import pytest
except ImportError:
    pytest = None

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.rag.parser import extract_text_from_pdf
from core.rag.chunker import chunk_document_pages
from core.rag.store import VectorStore
from core.rag.indexer import DocumentIndexer


class MockEmbedder:
    """Deterministic mock embedding client for testing."""
    def embed_text(self, text: str):
        # Return deterministic vector of length 4 based on text hash
        val = float(len(text) % 10)
        return [val, val * 0.5, 1.0, 0.0]

    def embed_batch(self, texts):
        return [self.embed_text(t) for t in texts]


def create_sample_pdf(file_path: str):
    """Creates a small real PDF fixture using PyMuPDF or pypdf."""
    try:
        import pymupdf
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((50, 72), "Sprint Planning and Definition of Done.\nEvery story must pass unit tests.")
        page2 = doc.new_page()
        page2.insert_text((50, 72), "Architecture and RAG Pipeline.\nDocuments are parsed, chunked, and embedded.")
        doc.save(file_path)
        doc.close()
        return True
    except ImportError:
        return False


def test_pdf_parsing_and_chunking():
    """Verify PDF text extraction and chunk header formatting."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
        temp_pdf = tf.name

    try:
        created = create_sample_pdf(temp_pdf)
        if not created:
            if pytest:
                pytest.skip("PyMuPDF not installed for PDF creation fixture.")
            else:
                return

        pages = extract_text_from_pdf(temp_pdf)
        assert len(pages) == 2
        assert "Definition of Done" in pages[0]["text"]
        assert "Architecture" in pages[1]["text"]

        chunks = chunk_document_pages("sample.pdf", pages)
        assert len(chunks) == 2
        assert "[Source: sample.pdf | Page: 1]" in chunks[0]["text"]
        assert "[Source: sample.pdf | Page: 2]" in chunks[1]["text"]
    finally:
        if os.path.exists(temp_pdf):
            os.remove(temp_pdf)


def test_vector_store_insert_and_search():
    """Verify SQLite vector store persistence and NumPy cosine similarity search."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db = tf.name

    try:
        store = VectorStore(db_path=temp_db)
        chunks = [
            {"chunk_id": "c1", "filename": "doc1.pdf", "page": 1, "chunk_index": 0, "text": "Header: RAG docs", "raw_text": "RAG docs"},
            {"chunk_id": "c2", "filename": "doc1.pdf", "page": 2, "chunk_index": 1, "text": "Header: Weather", "raw_text": "Weather forecast"},
        ]
        # Vectors with distinct cosine directions
        embeddings = [
            [1.0, 0.0, 0.0, 0.0],
            [0.0, 1.0, 0.0, 0.0],
        ]
        store.insert_chunks("doc1.pdf", "/path/doc1.pdf", "hash123", chunks, embeddings)

        status = store.get_status()
        assert status["total_files"] == 1
        assert status["total_chunks"] == 2

        # Search for vector closest to c1
        results = store.search([0.9, 0.1, 0.0, 0.0], top_k=1)
        assert len(results) == 1
        assert results[0]["chunk_id"] == "c1"
        assert results[0]["filename"] == "doc1.pdf"
        assert results[0]["score"] > 0.9
    finally:
        if os.path.exists(temp_db):
            os.remove(temp_db)


def test_document_indexer_skip_unchanged():
    """Verify change detection skips re-indexing unchanged files."""
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf_pdf:
        temp_pdf = tf_pdf.name
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf_db:
        temp_db = tf_db.name

    try:
        created = create_sample_pdf(temp_pdf)
        if not created:
            if pytest:
                pytest.skip("PyMuPDF not installed for PDF creation fixture.")
            else:
                return

        store = VectorStore(db_path=temp_db)
        indexer = DocumentIndexer(embedder=MockEmbedder(), store=store)

        # First run: indexed
        res1 = indexer.index_file(temp_pdf)
        assert res1["status"] == "indexed"
        assert res1["chunk_count"] == 2

        # Second run: skipped
        res2 = indexer.index_file(temp_pdf)
        assert res2["status"] == "skipped"
        assert res2["reason"] == "unchanged"

        # Force re-index: indexed
        res3 = indexer.index_file(temp_pdf, force=True)
        assert res3["status"] == "indexed"
    finally:
        if os.path.exists(temp_pdf):
            os.remove(temp_pdf)
        if os.path.exists(temp_db):
            os.remove(temp_db)


if __name__ == "__main__":
    test_pdf_parsing_and_chunking()
    print("test_pdf_parsing_and_chunking passed!")
    test_vector_store_insert_and_search()
    print("test_vector_store_insert_and_search passed!")
    test_document_indexer_skip_unchanged()
    print("test_document_indexer_skip_unchanged passed!")


def test_vector_store_closes_every_connection(tmp_path, monkeypatch):
    """Every store call must close its SQLite connection; open ones lock the file on Windows."""
    import sqlite3
    import core.rag.store as store_module

    opened = []
    real_connect = sqlite3.connect

    def tracking_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        opened.append(conn)
        return conn

    monkeypatch.setattr(store_module.sqlite3, "connect", tracking_connect)

    store = VectorStore(db_path=str(tmp_path / "store.db"))
    chunks = [{"chunk_id": "c1", "filename": "a.pdf", "page": 1, "chunk_index": 0, "text": "t", "raw_text": "t"}]
    store.insert_chunks("a.pdf", "/a.pdf", "h", chunks, [[1.0, 0.0]])
    store.get_file_metadata("a.pdf")
    store.search([1.0, 0.0])
    store.get_status()

    assert opened, "VectorStore did not open any connection"
    for conn in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            conn.execute("SELECT 1")  # raises only if the connection was closed
