"""First-run onboarding wizard — sets up planner profile (COP-82 / F9).

Skipped automatically if profile.is_onboarded is true.
Can be re-run from Settings → "Re-run setup wizard".
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.profile import load_profile, save_profile
from app.components.theme import ACCENTS

profile = load_profile()

st.title("🌸 Welcome to Bicholia")
st.caption("Set up your workspace in a few steps. You can change everything later in Settings.")

with st.form("onboarding_form"):
    st.subheader("About you")
    planner_name = st.text_input(
        "Your name", value=profile.get("planner_name", ""),
        placeholder="e.g. Priya Mehta",
    )

    col_c, col_l = st.columns(2)
    currency_opts = ["INR", "USD", "GBP", "EUR", "AED"]
    locale_opts = ["en-IN", "en-US", "en-GB"]
    currency = col_c.selectbox(
        "Currency", currency_opts,
        index=currency_opts.index(profile.get("currency", "INR")),
    )
    locale = col_l.selectbox(
        "Locale", locale_opts,
        index=locale_opts.index(profile.get("locale", "en-IN")),
    )

    st.subheader("Event types you manage")
    all_types = ["wedding", "corporate", "birthday", "anniversary", "gala", "sangeet", "other"]
    event_types = st.multiselect(
        "Select all that apply", all_types,
        default=profile.get("event_types", ["wedding", "corporate"]),
    )

    st.subheader("Appearance")
    accent = st.segmented_control(
        "Accent colour", list(ACCENTS),
        default=profile.get("accent", "Marigold"),
    )

    st.subheader("Privacy")
    privacy_opts = ["local", "ask", "allow"]
    privacy_labels = {
        "local": "🔒 Local only — never connect to external services",
        "ask":   "🔔 Ask me each time (recommended)",
        "allow": "🌐 Allow listed services without asking",
    }
    privacy_level = st.radio(
        "When Bicholia wants to use an external service (e.g. Google Calendar sync):",
        options=privacy_opts,
        format_func=lambda x: privacy_labels[x],
        index=privacy_opts.index(profile.get("privacy_level", "ask")),
    )

    submitted = st.form_submit_button("Save and continue →", type="primary")

if submitted:
    if not planner_name.strip():
        st.error("Please enter your name.")
    elif not event_types:
        st.error("Pick at least one event type.")
    else:
        save_profile({
            "is_onboarded": True,
            "planner_name": planner_name.strip(),
            "currency": currency,
            "locale": locale,
            "event_types": event_types,
            "accent": accent or "Marigold",
            "privacy_level": privacy_level,
        })
        st.session_state["accent"] = accent or "Marigold"
        st.success("All set! Redirecting…")
        st.rerun()

st.divider()
st.caption("Your data stays on this machine. Nothing is sent anywhere during setup.")
