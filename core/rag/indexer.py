import os
import hashlib
from typing import Dict, Any, Optional, List
from core.rag.parser import extract_text_from_pdf
from core.rag.chunker import chunk_document_pages
from core.rag.embedder import EmbeddingClient
from core.rag.store import VectorStore


CHUNKING_VERSION = "c2"  # 900-character chunks, split inside paragraphs (COP-115)


def calculate_file_hash(file_path: str) -> str:
    """Computes SHA-256 hash of a file for change detection."""
    hasher = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()


class DocumentIndexer:
    """Orchestrates parsing, chunking, embedding, and persistent storage of documents."""

    def __init__(
        self,
        embedder: Optional[EmbeddingClient] = None,
        store: Optional[VectorStore] = None,
    ):
        self.embedder = embedder or EmbeddingClient()
        self.store = store or VectorStore()

    def index_file(
        self,
        file_path: str,
        force: bool = False,
        event_id: Optional[str] = None,
        vendor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Indexes a single PDF file with change-detection skipping.

        If the file has not changed (and event/vendor tags match), skips re-indexing.
        If the file has changed, replaces existing chunks with new embeddings.
        """
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        filename = os.path.basename(file_path)
        # The suffix changes when chunking does, so files indexed with the old chunk size are redone.
        file_hash = f"{calculate_file_hash(file_path)}:{CHUNKING_VERSION}"

        # Change detection: check if already indexed with matching hash and tags
        existing = self.store.get_file_metadata(filename)
        if (
            existing
            and existing.get("file_hash") == file_hash
            and existing.get("event_id") == event_id
            and existing.get("vendor_id") == vendor_id
            and not force
        ):
            return {
                "filename": filename,
                "status": "skipped",
                "reason": "unchanged",
                "chunk_count": existing.get("chunk_count", 0),
                "event_id": event_id,
                "vendor_id": vendor_id,
            }

        # Parse PDF
        pages = extract_text_from_pdf(file_path)
        if not pages:
            return {
                "filename": filename,
                "status": "empty",
                "reason": "no text extracted",
                "chunk_count": 0,
                "event_id": event_id,
                "vendor_id": vendor_id,
            }

        # Chunk pages
        chunks = chunk_document_pages(filename, pages)
        texts = [c["text"] for c in chunks]

        # Generate embeddings
        embeddings = self.embedder.embed_batch(texts)

        # Store chunks and vectors
        self.store.insert_chunks(
            filename, file_path, file_hash, chunks, embeddings, event_id=event_id, vendor_id=vendor_id
        )

        return {
            "filename": filename,
            "status": "indexed",
            "page_count": len(pages),
            "chunk_count": len(chunks),
            "event_id": event_id,
            "vendor_id": vendor_id,
        }

    def index_directory(
        self,
        dir_path: str,
        force: bool = False,
        event_id: Optional[str] = None,
        vendor_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Indexes all PDF documents in a folder (or one PDF file) and reports status for the UI."""
        if os.path.isfile(dir_path) and dir_path.lower().endswith(".pdf"):
            walk = [(os.path.dirname(dir_path), [], [os.path.basename(dir_path)])]
        elif os.path.isdir(dir_path):
            walk = os.walk(dir_path)
        else:
            raise NotADirectoryError(f"Directory not found: {dir_path}")

        results: List[Dict[str, Any]] = []
        indexed_count = 0
        skipped_count = 0
        error_count = 0

        for root, _, files in walk:
            for file in sorted(files):
                if file.lower().endswith(".pdf"):
                    full_path = os.path.join(root, file)
                    try:
                        res = self.index_file(
                            full_path, force=force, event_id=event_id, vendor_id=vendor_id
                        )
                        results.append(res)
                        if res["status"] == "indexed":
                            indexed_count += 1
                        else:
                            skipped_count += 1
                    except Exception as e:
                        error_count += 1
                        results.append({
                            "filename": file,
                            "status": "error",
                            "error": str(e),
                        })

        return {
            "directory": dir_path,
            "event_id": event_id,
            "vendor_id": vendor_id,
            "total_files": len(results),
            "indexed": indexed_count,
            "skipped": skipped_count,
            "errors": error_count,
            "details": results,
            "store_status": self.store.get_status(event_id=event_id),
        }
