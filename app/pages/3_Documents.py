"""Documents page — add a folder, index its PDFs, and see per-file status (COP-47 / U-03).

Wired to the real ingestion layer: ``DocumentIndexer.index_directory`` (parse → chunk → embed →
store) and ``VectorStore.get_status`` for the inventory. Indexing embeds via Ollama, so with the
daemon down each file is reported as an error rather than crashing the page.
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import get_indexer, render_sidebar_status

st.set_page_config(page_title="Documents — AI Copilot", page_icon="📄", layout="wide")
render_sidebar_status()

indexer = get_indexer()

st.session_state.setdefault("docs_last_folder", "")
st.session_state.setdefault("docs_last_result", None)

st.title("📄 Documents")
st.caption("Index your PDFs so the copilot can answer from them, with citations.")

_STATUS_ICON = {"indexed": "✅", "skipped": "⏭️", "empty": "⚪", "error": "❌"}


def _index(path: str, force: bool) -> None:
    """Run the indexer over a folder, streaming status into a st.status panel."""
    with st.status(f"Indexing PDFs in `{path}`…", expanded=True) as status:
        try:
            result = indexer.index_directory(path, force=force)
        except Exception as exc:  # NotADirectoryError or an unexpected store failure
            status.update(label="Indexing failed", state="error")
            st.error(str(exc))
            return
        st.session_state["docs_last_folder"] = path
        st.session_state["docs_last_result"] = result
        status.update(
            label=(f"Done · {result['indexed']} indexed · {result['skipped']} skipped · "
                   f"{result['errors']} error(s)"),
            state="complete",
        )


with st.container(border=True):
    st.subheader("Add a folder")
    folder = st.text_input("Folder path", value=st.session_state["docs_last_folder"],
                           placeholder="/path/to/your/pdfs")
    col_btn, col_force = st.columns([1, 2])
    index_clicked = col_btn.button("Index folder", type="primary")
    force = col_force.checkbox("Force re-index (ignore unchanged files)")

    if index_clicked:
        clean = os.path.expanduser(folder.strip())
        if not clean:
            st.warning("Enter a folder path first.")
        elif not os.path.isdir(clean):
            st.error(f"Not a folder: `{folder}`")
        else:
            _index(clean, force)

result = st.session_state["docs_last_result"]
if result:
    st.subheader("Last run")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Files", result["total_files"])
    m2.metric("Indexed", result["indexed"])
    m3.metric("Skipped", result["skipped"])
    m4.metric("Errors", result["errors"])
    rows = []
    for detail in result.get("details", []):
        rows.append({
            "": _STATUS_ICON.get(detail.get("status"), "•"),
            "File": detail.get("filename", "?"),
            "Status": detail.get("status", "?"),
            "Chunks": detail.get("chunk_count", 0),
            "Note": detail.get("reason") or detail.get("error") or "",
        })
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)

st.divider()

with st.container(border=True):
    st.subheader("Indexed files")
    store_status = indexer.store.get_status()
    c1, c2 = st.columns(2)
    c1.metric("Files indexed", store_status["total_files"])
    c2.metric("Total chunks", store_status["total_chunks"])

    if store_status["files"]:
        file_rows = [
            {"File": f["filename"], "Chunks": f["chunk_count"], "Indexed at": f["indexed_at"]}
            for f in store_status["files"]
        ]
        st.dataframe(file_rows, use_container_width=True, hide_index=True)
        if st.button("Re-index last folder (force)", disabled=not st.session_state["docs_last_folder"]):
            _index(st.session_state["docs_last_folder"], force=True)
            st.rerun()
    else:
        st.caption("No files indexed yet. Add a folder above to get started.")
