"""Today page — morning brief, events, weather (placeholder shell; filled in an end-term ticket)."""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import render_sidebar_status

st.set_page_config(page_title="Today — AI Copilot", page_icon="📅", layout="wide")
render_sidebar_status()

st.title("📅 Today")
st.caption("Your morning brief at a glance.")

col1, col2 = st.columns([2, 1])
with col1:
    with st.container(border=True):
        st.subheader("Morning brief")
        st.info("Calendar + weather + news land here in the end-term brief ticket (F8).", icon="🧭")
    with st.container(border=True):
        st.subheader("Today's events")
        st.caption("Pulled from Google / Outlook calendar once connections are wired (F8).")
with col2:
    with st.container(border=True):
        st.subheader("Weather")
        st.caption("Local weather via the web tools (F5 / COP-40).")

st.divider()
st.caption("Placeholder page from the COP-35 shell. Feature work is scheduled end-term.")
