import os
from typing import List, Dict, Any


def extract_text_from_pdf(file_path: str) -> List[Dict[str, Any]]:
    """Extracts text and page-level metadata from a PDF file.

    Uses PyMuPDF (fitz) for high performance and layout fidelity,
    falling back to pypdf if PyMuPDF is unavailable.

    Returns a list of dicts: [{"page": int, "text": str}]
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"PDF file not found: {file_path}")

    pages = []

    # 1. Try PyMuPDF
    try:
        import pymupdf  # type: ignore
        doc = pymupdf.open(file_path)
        for page_num in range(len(doc)):
            page = doc[page_num]
            text = page.get_text()
            if text and text.strip():
                pages.append({"page": page_num + 1, "text": text.strip()})
        doc.close()
        return pages
    except ImportError:
        pass

    # 2. Fallback to pypdf
    try:
        import pypdf  # type: ignore
        reader = pypdf.PdfReader(file_path)
        for idx, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            if text and text.strip():
                pages.append({"page": idx + 1, "text": text.strip()})
        return pages
    except ImportError:
        raise ImportError(
            "No PDF parser installed. Please install pymupdf (`pip install pymupdf`) or pypdf (`pip install pypdf`)."
        )
