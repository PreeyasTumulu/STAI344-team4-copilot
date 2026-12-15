import re
from typing import List, Dict, Any


def _split_long(text: str, limit: int) -> List[str]:
    """Pieces no longer than `limit`: by line, then by sentence, then at a space. PDF text often
    has no blank lines, so paragraphs alone leave a whole page as one chunk (COP-115)."""
    if len(text) <= limit:
        return [text]
    for pattern in (r"\n", r"(?<=[.!?;])\s+", r"\s+"):
        parts = [p.strip() for p in re.split(pattern, text) if p.strip()]
        if len(parts) > 1:
            return [piece for part in parts for piece in _split_long(part, limit)]
    return [text[i:i + limit] for i in range(0, len(text), limit)]


def chunk_document_pages(
    filename: str,
    pages: List[Dict[str, Any]],
    target_chunk_chars: int = 900,
    overlap_chars: int = 180,
) -> List[Dict[str, Any]]:
    """Chunks extracted PDF pages with section/page attribution.

    Each chunk is prefixed with: `[Source: {filename} | Page: {page}]`
    Target chunk size: ~225 tokens (900 characters) with ~45 token overlap (180 characters) (COP-115).
    """
    chunks = []
    chunk_index = 0

    for page_data in pages:
        page_num = page_data["page"]
        text = page_data["text"]

        # If page text fits within a single chunk, preserve page boundary intact
        if len(text) <= target_chunk_chars:
            header = f"[Source: {filename} | Page: {page_num}]\n"
            chunks.append({
                "chunk_id": f"{filename}_{page_num}_{chunk_index}",
                "filename": filename,
                "page": page_num,
                "chunk_index": chunk_index,
                "text": header + text,
                "raw_text": text,
            })
            chunk_index += 1
            continue

        # Split long page text into paragraphs or sentences
        paragraphs = [piece for para in re.split(r"\n\s*\n", text)
                      for piece in _split_long(para.strip(), target_chunk_chars)]
        current_chunk = []
        current_len = 0

        for para in paragraphs:
            para = para.strip()
            if not para:
                continue

            if current_len + len(para) + 1 > target_chunk_chars and current_chunk:
                combined_text = "\n".join(current_chunk)
                header = f"[Source: {filename} | Page: {page_num}]\n"
                chunks.append({
                    "chunk_id": f"{filename}_{page_num}_{chunk_index}",
                    "filename": filename,
                    "page": page_num,
                    "chunk_index": chunk_index,
                    "text": header + combined_text,
                    "raw_text": combined_text,
                })
                chunk_index += 1

                # Overlap: keep the last paragraph if under overlap_chars
                if len(current_chunk[-1]) <= overlap_chars:
                    current_chunk = [current_chunk[-1], para]
                    current_len = len(current_chunk[0]) + len(para) + 2
                else:
                    current_chunk = [para]
                    current_len = len(para)
            else:
                current_chunk.append(para)
                current_len += len(para) + 2

        if current_chunk:
            combined_text = "\n".join(current_chunk)
            header = f"[Source: {filename} | Page: {page_num}]\n"
            chunks.append({
                "chunk_id": f"{filename}_{page_num}_{chunk_index}",
                "filename": filename,
                "page": page_num,
                "chunk_index": chunk_index,
                "text": header + combined_text,
                "raw_text": combined_text,
            })
            chunk_index += 1

    return chunks
