"""Builds the PDFs for the RAG eval set (COP-44) from a frozen copy of the project docs.

The course PDFs are not in the repo, so evals/datasets/rag.jsonl asks about our own project
documents instead. They are taken from commit SOURCE_COMMIT (not the working copy), so the page
numbers in rag.jsonl stay valid when the docs change. The PDFs are committed; rerun this only to
rebuild them (needs pandoc and PyMuPDF):

    python evals/datasets/rag_docs/build_pdfs.py
"""
import os
import subprocess

import pymupdf

SOURCE_COMMIT = "f587751"  # main on 13 Nov 2026 (after COP-42)
DOCS = {"prd.pdf": "docs/PRD.md", "team_guide.pdf": "docs/TEAM_GUIDE.md", "test_plan.pdf": "docs/TEST_PLAN.md"}
HERE = os.path.dirname(os.path.abspath(__file__))
CSS = "body { font-family: sans-serif; font-size: 10pt; } table, td, th { border: 1px solid #999; } code { font-family: monospace; }"


def build(name: str, source: str) -> int:
    markdown = subprocess.run(["git", "show", f"{SOURCE_COMMIT}:{source}"], capture_output=True, text=True, check=True).stdout
    html = subprocess.run(["pandoc", "-f", "gfm", "-t", "html"], input=markdown, capture_output=True, text=True, check=True).stdout
    story = pymupdf.Story(html=html, user_css=CSS)
    writer = pymupdf.DocumentWriter(os.path.join(HERE, name))
    page_rect, content = pymupdf.paper_rect("a4"), pymupdf.paper_rect("a4") + (50, 50, -50, -50)
    more, pages = True, 0
    while more:
        device = writer.begin_page(page_rect)
        more, _ = story.place(content)
        story.draw(device)
        writer.end_page()
        pages += 1
    writer.close()
    # Embed only the glyphs used, so the committed PDFs stay small.
    path = os.path.join(HERE, name)
    doc = pymupdf.open(path)
    doc.subset_fonts()
    doc.save(path + ".tmp", garbage=4, deflate=True)
    doc.close()
    os.replace(path + ".tmp", path)
    return pages


if __name__ == "__main__":
    for name, source in DOCS.items():
        print(f"{name}: {build(name, source)} pages from {source} @ {SOURCE_COMMIT}")
