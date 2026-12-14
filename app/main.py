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

from app.components.passcode import require_passcode
from app.components.profile import load_profile
from app.components.theme import inject_theme_css
from core.privacy import egress, retention

st.set_page_config(page_title="Bicholia", page_icon="💍", layout="wide")

profile = load_profile()
st.session_state.setdefault("accent", profile.get("accent", "Marigold"))
inject_theme_css(st.session_state["accent"])

# COP-86: other devices (the phone over `tailscale serve`) must unlock first. Runs before
# st.navigation, so every page, a refresh and a second tab all pass through it.
require_passcode()

if profile.get("is_onboarded"):
    # The wizard's privacy choice drives the egress gate. Done here, on every run, so it also
    # applies to profiles saved before this and after "Re-run setup wizard".
    mode = "strict_local" if profile.get("privacy_level") == "local" else "ask"
    if egress.get_gate().settings()["mode"] != mode:
        egress.get_gate().set_mode(mode)

    # COP-97: erase events past the retention period, old trace text and year-old egress lines.
    # Once per process, so a click (a Streamlit rerun) never waits for it.
    retention.run_on_startup()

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
        st.Page("pages/7_Traces.py",    title="Traces",    icon="🔎",  url_path="traces"),
    ]

st.navigation(pages, position="top").run()
