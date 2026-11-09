import os
import sqlite3
from contextlib import contextmanager
from typing import List, Dict, Any, Iterator, Optional
import numpy as np


class VectorStore:
    """Embedded SQLite vector store with NumPy vectorized cosine similarity.

    Stores document chunks, metadata, and float32 embedding vectors in SQLite.
    Zero cloud egress, persistent single-file storage, sub-millisecond query latency.
    """

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
            data_dir = os.path.join(base_dir, "data")
            os.makedirs(data_dir, exist_ok=True)
            db_path = os.path.join(data_dir, "vector_store.db")
        self.db_path = db_path
        self._init_db()

    @contextmanager
    def _get_connection(self) -> Iterator[sqlite3.Connection]:
        """Opens a connection, commits (or rolls back on error) and always closes it.

        `with sqlite3.connect(...)` alone only commits; the connection stays open and keeps
        the database file locked on Windows.
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS document_files (
                    filename TEXT PRIMARY KEY,
                    file_path TEXT NOT NULL,
                    file_hash TEXT NOT NULL,
                    indexed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    chunk_count INTEGER NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS document_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    page INTEGER NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    text TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    FOREIGN KEY (filename) REFERENCES document_files(filename) ON DELETE CASCADE
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_filename ON document_chunks(filename)")
            conn.commit()

    def get_file_metadata(self, filename: str) -> Optional[Dict[str, Any]]:
        """Retrieves stored metadata and hash for an indexed file."""
        with self._get_connection() as conn:
            row = conn.execute("SELECT * FROM document_files WHERE filename = ?", (filename,)).fetchone()
            if row:
                return dict(row)
        return None

    def delete_file_chunks(self, filename: str) -> None:
        """Deletes all existing chunks for a file (used during re-indexing)."""
        with self._get_connection() as conn:
            conn.execute("DELETE FROM document_chunks WHERE filename = ?", (filename,))
            conn.execute("DELETE FROM document_files WHERE filename = ?", (filename,))
            conn.commit()

    def insert_chunks(
        self,
        filename: str,
        file_path: str,
        file_hash: str,
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]],
    ) -> None:
        """Inserts or replaces all chunks and embeddings for a document."""
        self.delete_file_chunks(filename)
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO document_files (filename, file_path, file_hash, chunk_count) VALUES (?, ?, ?, ?)",
                (filename, file_path, file_hash, len(chunks)),
            )
            for chunk, emb in zip(chunks, embeddings):
                emb_bytes = np.array(emb, dtype=np.float32).tobytes()
                conn.execute(
                    """
                    INSERT INTO document_chunks (chunk_id, filename, page, chunk_index, text, raw_text, embedding)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk["chunk_id"],
                        filename,
                        chunk["page"],
                        chunk["chunk_index"],
                        chunk["text"],
                        chunk["raw_text"],
                        emb_bytes,
                    ),
                )
            conn.commit()

    def search(self, query_embedding: List[float], top_k: int = 3) -> List[Dict[str, Any]]:
        """Finds top-k most similar chunks using vectorized cosine similarity."""
        with self._get_connection() as conn:
            rows = conn.execute("SELECT chunk_id, filename, page, chunk_index, text, raw_text, embedding FROM document_chunks").fetchall()

        if not rows:
            return []

        q_vec = np.array(query_embedding, dtype=np.float32)
        q_norm = np.linalg.norm(q_vec)
        if q_norm == 0:
            return []

        ids, filenames, pages, texts, vectors = [], [], [], [], []
        for r in rows:
            ids.append(r["chunk_id"])
            filenames.append(r["filename"])
            pages.append(r["page"])
            texts.append(r["text"])
            vectors.append(np.frombuffer(r["embedding"], dtype=np.float32))

        doc_matrix = np.vstack(vectors)  # Shape: (N, D)
        doc_norms = np.linalg.norm(doc_matrix, axis=1)
        doc_norms[doc_norms == 0] = 1e-9

        # Cosine similarities: dot product / (q_norm * doc_norms)
        similarities = np.dot(doc_matrix, q_vec) / (q_norm * doc_norms)

        top_indices = np.argsort(similarities)[::-1][:top_k]

        results = []
        for idx in top_indices:
            results.append({
                "chunk_id": ids[idx],
                "filename": filenames[idx],
                "page": pages[idx],
                "text": texts[idx],
                "score": float(similarities[idx]),
            })
        return results

    def get_status(self) -> Dict[str, Any]:
        """Returns inventory summary of indexed files and chunks."""
        with self._get_connection() as conn:
            files = conn.execute("SELECT filename, file_path, indexed_at, chunk_count FROM document_files").fetchall()
            total_chunks = conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]

        return {
            "total_files": len(files),
            "total_chunks": total_chunks,
            "files": [dict(f) for f in files],
        }
