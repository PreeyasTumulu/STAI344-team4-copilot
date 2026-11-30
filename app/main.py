"""AI Copilot — multipage Streamlit entry point (COP-35 / U-01).

Run from the repo root:

    streamlit run app/main.py

Built from the R2 decision (docs/research/R2-ui-mockups.md): the Option A sidebar-classic
shell with Option C chat polish. Feature pages live in app/pages/ and Streamlit auto-lists
them in the sidebar.
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import APP_ICON, APP_TITLE, PAGES, render_sidebar_status

st.set_page_config(page_title=f"{APP_TITLE} — Team 4444", page_icon=APP_ICON, layout="wide")

render_sidebar_status()

st.title(f"{APP_ICON} {APP_TITLE}")
st.markdown(
    "A private, local-first desktop copilot. It answers from your files, summarises your day "
    "from your calendar, looks things up on the web, and runs simple actions on your "
    "computer — **always asking before anything risky.**"
)

st.subheader("Pages")
cols = st.columns(3)
for idx, (name, icon, desc) in enumerate(PAGES):
    with cols[idx % 3]:
        with st.container(border=True):
            st.markdown(f"#### {icon} {name}")
            st.caption(desc)

st.info("Pick a page from the sidebar to get started — **Events** and **Vendors** manage your celebrations and supplier directory.", icon="👈")
st.caption("Sprint 4 · mid-term baseline · built on Ollama · LangGraph · Pydantic AI · Streamlit")
