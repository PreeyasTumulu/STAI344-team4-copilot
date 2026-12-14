import os
import re
import sqlite3
from contextlib import contextmanager
from typing import List, Dict, Any, Iterator, Optional
import numpy as np

_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "do", "does", "for",
    "from", "how", "i", "in", "is", "it", "me", "my", "of", "on", "or", "our",
    "that", "the", "their", "this", "to", "us", "was", "we", "what", "when",
    "where", "which", "who", "will", "with", "you", "your",
})


def _tokenize_keywords(text: str) -> List[str]:
    return [t for t in re.findall(r"[a-z0-9]{2,}", (text or "").lower()) if t not in _STOPWORDS]


def _lexical_score(query_tokens: List[str], doc_text: str) -> float:
    if not query_tokens or not doc_text:
        return 0.0
    doc_lower = doc_text.lower()
    doc_tokens = set(re.findall(r"[a-z0-9]{2,}", doc_lower))
    matched = sum(1 for qt in query_tokens if qt in doc_tokens or qt in doc_lower)
    return matched / len(query_tokens)


class VectorStore:
    """Embedded SQLite vector store with NumPy vectorized cosine similarity.

    Stores document chunks, metadata, and float32 embedding vectors in SQLite.
    Zero cloud egress, persistent single-file storage, sub-millisecond query latency.
    """

    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
            # BICHOLIA_DATA_DIR points tests (COP-73) at a temporary folder instead of data/
            data_dir = os.environ.get("BICHOLIA_DATA_DIR") or os.path.join(base_dir, "data")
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
        conn.execute("PRAGMA secure_delete = ON")  # overwrite deleted rows, or the file keeps their text (COP-110)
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
                    chunk_count INTEGER NOT NULL,
                    event_id TEXT,
                    vendor_id TEXT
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
                    event_id TEXT,
                    vendor_id TEXT,
                    FOREIGN KEY (filename) REFERENCES document_files(filename) ON DELETE CASCADE
                )
            """)
            # Schema migration for existing tables created before COP-59
            f_cols = [r["name"] for r in conn.execute("PRAGMA table_info(document_files)").fetchall()]
            if "event_id" not in f_cols:
                conn.execute("ALTER TABLE document_files ADD COLUMN event_id TEXT")
            if "vendor_id" not in f_cols:
                conn.execute("ALTER TABLE document_files ADD COLUMN vendor_id TEXT")

            c_cols = [r["name"] for r in conn.execute("PRAGMA table_info(document_chunks)").fetchall()]
            if "event_id" not in c_cols:
                conn.execute("ALTER TABLE document_chunks ADD COLUMN event_id TEXT")
            if "vendor_id" not in c_cols:
                conn.execute("ALTER TABLE document_chunks ADD COLUMN vendor_id TEXT")

            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_filename ON document_chunks(filename)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_event_id ON document_chunks(event_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_chunks_vendor_id ON document_chunks(vendor_id)")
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

    def delete_event(self, event_id: str) -> int:
        """Deletes every document chunk and file record of an event (COP-97). Returns the number of
        files removed. The uploaded files themselves are removed by the caller."""
        with self._get_connection() as conn:
            files = conn.execute("SELECT COUNT(*) FROM document_files WHERE event_id = ?", (event_id,)).fetchone()[0]
            conn.execute("DELETE FROM document_chunks WHERE event_id = ?", (event_id,))
            conn.execute("DELETE FROM document_files WHERE event_id = ?", (event_id,))
            conn.commit()
        return files

    def file_paths(self, event_id: str) -> List[str]:
        """Paths of the files uploaded for an event."""
        with self._get_connection() as conn:
            return [r[0] for r in conn.execute(
                "SELECT file_path FROM document_files WHERE event_id = ? AND file_path IS NOT NULL", (event_id,))]

    def insert_chunks(
        self,
        filename: str,
        file_path: str,
        file_hash: str,
        chunks: List[Dict[str, Any]],
        embeddings: List[List[float]],
        event_id: Optional[str] = None,
        vendor_id: Optional[str] = None,
    ) -> None:
        """Inserts or replaces all chunks and embeddings for a document with optional event/vendor tags."""
        self.delete_file_chunks(filename)
        with self._get_connection() as conn:
            conn.execute(
                "INSERT INTO document_files (filename, file_path, file_hash, chunk_count, event_id, vendor_id) VALUES (?, ?, ?, ?, ?, ?)",
                (filename, file_path, file_hash, len(chunks), event_id, vendor_id),
            )
            for chunk, emb in zip(chunks, embeddings):
                emb_bytes = np.array(emb, dtype=np.float32).tobytes()
                c_event_id = chunk.get("event_id", event_id)
                c_vendor_id = chunk.get("vendor_id", vendor_id)
                conn.execute(
                    """
                    INSERT INTO document_chunks (chunk_id, filename, page, chunk_index, text, raw_text, embedding, event_id, vendor_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        chunk["chunk_id"],
                        filename,
                        chunk["page"],
                        chunk["chunk_index"],
                        chunk["text"],
                        chunk["raw_text"],
                        emb_bytes,
                        c_event_id,
                        c_vendor_id,
                    ),
                )
            conn.commit()

    def search(
        self,
        query_embedding: List[float],
        top_k: int = 3,
        event_id: Optional[str] = None,
        vendor_id: Optional[str] = None,
        query_text: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Finds top-k most similar chunks using vectorized cosine similarity + optional lexical rerank.
        Optionally pre-filters chunks by event_id and/or vendor_id before ranking.
        """
        sql = "SELECT chunk_id, filename, page, chunk_index, text, raw_text, embedding, event_id, vendor_id FROM document_chunks"
        params: List[Any] = []
        conditions: List[str] = []
        if event_id is not None:
            conditions.append("event_id = ?")
            params.append(event_id)
        if vendor_id is not None:
            conditions.append("vendor_id = ?")
            params.append(vendor_id)
        if conditions:
            sql += " WHERE " + " AND ".join(conditions)

        with self._get_connection() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()

        if not rows:
            return []

        q_vec = np.array(query_embedding, dtype=np.float32)
        q_norm = np.linalg.norm(q_vec)
        if q_norm == 0:
            return []

        ids, filenames, pages, texts, raw_texts, vectors, ev_ids, vn_ids = [], [], [], [], [], [], [], []
        for r in rows:
            ids.append(r["chunk_id"])
            filenames.append(r["filename"])
            pages.append(r["page"])
            texts.append(r["text"])
            raw_texts.append(r["raw_text"] or r["text"])
            vectors.append(np.frombuffer(r["embedding"], dtype=np.float32))
            ev_ids.append(r["event_id"])
            vn_ids.append(r["vendor_id"])

        doc_matrix = np.vstack(vectors)  # Shape: (N, D)
        doc_norms = np.linalg.norm(doc_matrix, axis=1)
        doc_norms[doc_norms == 0] = 1e-9

        # Cosine similarities: dot product / (q_norm * doc_norms)
        similarities = np.dot(doc_matrix, q_vec) / (q_norm * doc_norms)
        scores = similarities

        q_tokens = _tokenize_keywords(query_text) if query_text else []
        if q_tokens:
            lex = np.array([_lexical_score(q_tokens, rt) for rt in raw_texts], dtype=np.float32)
            scores = 0.68 * np.clip(similarities, 0.0, 1.0) + 0.32 * lex

        top_indices = np.argsort(scores)[::-1][:top_k]

        results = []
        for idx in top_indices:
            results.append({
                "chunk_id": ids[idx],
                "filename": filenames[idx],
                "page": pages[idx],
                "text": texts[idx],
                "score": float(scores[idx]),
                "event_id": ev_ids[idx],
                "vendor_id": vn_ids[idx],
            })
        return results

    def get_status(self, event_id: Optional[str] = None) -> Dict[str, Any]:
        """Returns inventory summary of indexed files and chunks, optionally filtered by event_id."""
        with self._get_connection() as conn:
            if event_id is not None:
                files = conn.execute(
                    "SELECT filename, file_path, indexed_at, chunk_count, event_id, vendor_id FROM document_files WHERE event_id = ?",
                    (event_id,),
                ).fetchall()
                total_chunks = conn.execute(
                    "SELECT COUNT(*) FROM document_chunks WHERE event_id = ?",
                    (event_id,),
                ).fetchone()[0]
            else:
                files = conn.execute(
                    "SELECT filename, file_path, indexed_at, chunk_count, event_id, vendor_id FROM document_files"
                ).fetchall()
                total_chunks = conn.execute("SELECT COUNT(*) FROM document_chunks").fetchone()[0]

        return {
            "total_files": len(files),
            "total_chunks": total_chunks,
            "event_id": event_id,
            "files": [dict(f) for f in files],
        }
