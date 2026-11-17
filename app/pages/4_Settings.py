"""Settings page — model/provider + cloud toggle (placeholder shell; full flow in COP-48)."""
import os
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from app.components.resources import render_sidebar_status
from core.config import get_settings

st.set_page_config(page_title="Settings — AI Copilot", page_icon="⚙️", layout="wide")
render_sidebar_status()

settings = get_settings()

st.title("⚙️ Settings")
st.caption("Choose models and providers, and control cloud access.")

with st.container(border=True):
    st.subheader("Model & provider")
    st.markdown(f"- **Chat model** · `{settings.ollama_model}`")
    st.markdown(f"- **Fast model** · `{settings.ollama_fast_model}`")
    st.markdown(f"- **Embeddings** · `{settings.ollama_embed_model}`")
    st.caption("Switching models from the UI lands in **COP-48**.")

with st.container(border=True):
    st.subheader("Cloud models")
    st.toggle("Enable cloud models (Groq / OpenRouter)", value=False, disabled=True)
    st.caption("Off by default. Keys stay in `.env`. Full toggle + provider status in **COP-48**.")

st.divider()
st.caption("Placeholder page from the COP-35 shell. Full model + cloud controls are COP-48.")
