"""Bicholia — multipage Streamlit entry point with top navigation (COP-67).

Run from the repo root:

    streamlit run app/main.py
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.profile import load_profile
from app.components.theme import inject_theme_css

st.set_page_config(page_title="Bicholia", page_icon="💍", layout="wide")

profile = load_profile()
st.session_state.setdefault("accent", profile.get("accent", "Marigold"))
inject_theme_css(st.session_state["accent"])

if not profile.get("is_onboarded"):
    pages = [
        st.Page("pages/0_Onboarding.py", title="Setup", icon="🌸", default=True),
    ]
else:
    pages = [
        st.Page("pages/2_Today.py",     title="Today",     icon="🗓️",  default=True),
        st.Page("pages/5_Events.py",    title="Events",    icon="🎉",  url_path="events"),
        st.Page("pages/6_Vendors.py",   title="Vendors",   icon="🤝",  url_path="vendors"),
        st.Page("pages/1_Chat.py",      title="Chat",      icon="💬",  url_path="chat"),
        st.Page("pages/3_Documents.py", title="Documents", icon="📄",  url_path="documents"),
        st.Page("pages/4_Settings.py",  title="Settings",  icon="⚙️",  url_path="settings"),
    ]

st.navigation(pages, position="top").run()
