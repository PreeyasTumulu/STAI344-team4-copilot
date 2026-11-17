"""Documents page — indexed files + add folder (placeholder shell; full flow in COP-47)."""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import render_sidebar_status

st.set_page_config(page_title="Documents — AI Copilot", page_icon="📄", layout="wide")
render_sidebar_status()

st.title("📄 Documents")
st.caption("Index your files so the copilot can answer from them, with citations.")

with st.container(border=True):
    st.subheader("Add a folder")
    st.text_input("Folder path", placeholder="/path/to/your/pdfs", disabled=True)
    st.button("Index folder", disabled=True)
    st.caption("Wired to the RAG indexer in **COP-47**.")

with st.container(border=True):
    st.subheader("Indexed files")
    st.caption("File · pages · chunks · indexed-at — from the SQLite vector store (COP-47).")

st.divider()
st.caption("Placeholder page from the COP-35 shell. Full add-folder + status flow is COP-47.")
