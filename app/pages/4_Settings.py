"""Settings page — model choice + cloud toggle (COP-48).

Lets the user pick the chat model from config/models.yaml (persisted for the session so the
sidebar updates), toggle cloud models (off by default), and see whether the Groq / OpenRouter
keys are set — never their values. The toggle is session-only; .env (CLOUD_ENABLED) remains the
authoritative switch for actually routing prompts to a provider.
"""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import get_client, render_sidebar_status, selected_model
from core.config import get_settings, load_cloud_config, load_model_roles

st.set_page_config(page_title="Settings — AI Copilot", page_icon="⚙️", layout="wide")
render_sidebar_status()

settings = get_settings()
roles = load_model_roles()
cloud = load_cloud_config()

st.title("⚙️ Settings")
st.caption("Choose models and providers, and control cloud access. Keys live in `.env` only.")

# ---- Local models -----------------------------------------------------------------
with st.container(border=True):
    st.subheader("Local models")

    # Candidate chat models: configured roles + their fallbacks + anything pulled in Ollama.
    candidates = []
    for role_name in ("chat", "fast"):
        role = roles.get(role_name)
        if role:
            candidates.append(role.model)
            if role.fallback_model:
                candidates.append(role.fallback_model)
    try:
        for m in get_client().check_health().get("available_models", []):
            candidates.append(m)
    except Exception:
        pass
    candidates.append(settings.ollama_model)
    candidates.append(selected_model())
    options = list(dict.fromkeys([c for c in candidates if c]))  # dedupe, keep order

    index = options.index(selected_model()) if selected_model() in options else 0
    st.selectbox(
        "Chat model", options, index=index, key="selected_model",
        help="From config/models.yaml plus any models pulled in Ollama. Persists for this session.",
    )
    st.button(
        "Reset to default",
        on_click=lambda: st.session_state.update(selected_model=settings.ollama_model),
        help=f"Back to the configured default (`{settings.ollama_model}`).",
    )

    st.caption(
        f"Fast role `{settings.ollama_fast_model}` · Embeddings `{settings.ollama_embed_model}` "
        "— configured in `config/models.yaml`."
    )

# ---- Cloud models -----------------------------------------------------------------
key_present = {
    "groq": settings.groq_api_key is not None,
    "openrouter": settings.openrouter_api_key is not None,
}

with st.container(border=True):
    st.subheader("Cloud models")
    st.toggle(
        "Use cloud models (Groq / OpenRouter)", value=False, key="cloud_enabled_session",
        help="Session-only preview. The authoritative switch is CLOUD_ENABLED in .env.",
    )

    if st.session_state.get("cloud_enabled_session"):
        st.warning("⚠️ Prompts will be sent to a cloud provider — they leave this machine.")
        active = next((p for p in ("groq", "openrouter") if key_present[p]), None)
        if active:
            st.info(f"Active provider: **{active.title()}** · model `{cloud.providers[active].model}`")
        else:
            st.error("No cloud key is set. Add GROQ_API_KEY or OPENROUTER_API_KEY to `.env`.")
    else:
        st.caption("Off by default. Local Ollama is used for every request.")

    st.markdown("**API keys** — presence only, values are never shown:")
    for provider, env_var in (("groq", "GROQ_API_KEY"), ("openrouter", "OPENROUTER_API_KEY")):
        mark = "✅ set" if key_present[provider] else "❌ not set"
        st.markdown(f"- `{env_var}` · {mark}")

    st.caption("This toggle is session-only. For a permanent default set `CLOUD_ENABLED=true` in `.env`.")

# ---- Vendor Category Custom Fields (COP-69 / U-12) ------------------------
with st.container(border=True):
    st.subheader("Vendor Category Custom Fields (U-12)")
    st.caption("Define category-specific fields displayed when creating or evaluating vendors.")

    DEFAULT_TEMPLATES = {
        "catering": "per_plate_price (INR), dietary (veg/non-veg/jain), min_guarantee_guests",
        "venue": "guest_capacity, curfew_time, damage_deposit_inr, outside_catering_allowed",
        "photography": "deliverables_summary, drone_coverage, raw_footage_policy",
        "videography": "trailer_length, resolution_4k, delivery_days",
        "music_dj": "sound_setup_included, overtime_hourly_rate, genres",
        "florist": "mandap_included, imported_flowers, setup_start_hours",
        "decor": "theme_palette, lighting_rig, teardown_curfew",
        "hair_makeup": "bridal_hd_makeup, drape_assistance, team_size",
        "invitations": "digital_card, physical_box_card, calligraphy",
        "transport": "fleet_type, hourly_rate, driver_allowance",
        "other": "service_scope, payment_terms",
    }

    if "category_custom_templates" not in st.session_state:
        st.session_state["category_custom_templates"] = DEFAULT_TEMPLATES.copy()

    cat_choice = st.selectbox("Select Vendor Category to Inspect / Configure", list(DEFAULT_TEMPLATES.keys()))
    current_val = st.session_state["category_custom_templates"].get(cat_choice, "")

    new_val = st.text_input(
        f"Custom Specifications for '{cat_choice.title()}'",
        value=current_val,
        help="Comma-separated field names and types.",
    )
    if st.button("Update Category Template"):
        st.session_state["category_custom_templates"][cat_choice] = new_val
        st.success(f"Updated specifications for {cat_choice.title()}!")
        st.rerun()
