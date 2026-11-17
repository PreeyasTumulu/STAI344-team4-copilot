"""Shared Streamlit resources for every page (COP-35 / U-01).

Why cache: without ``st.cache_resource`` the old single-page app built a fresh
``OllamaClient`` on every button click, which reset the sliding-window rate limiter and
re-compiled the graph each rerun (PRD 4.5). Here the client and graph are created once per
session and reused by all pages, and the graph shares the same cached client the sidebar
uses for its health check.
"""
import os
import sys

# Make the `core` package importable regardless of which page Streamlit runs as the
# entry point (Streamlit puts the entry script's own directory on sys.path, not the root).
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import streamlit as st

from core.config import get_settings
from core.graph import CopilotGraph
from core.llm_client import OllamaClient
from core.rag.indexer import DocumentIndexer

APP_TITLE = "AI Copilot"
APP_ICON = "🤖"

# (label, icon, one-line description) — single source for the home page cards and nav copy.
PAGES = [
    ("Chat", "💬", "Ask the copilot — streamed answers, sources and a metrics line."),
    ("Today", "📅", "Morning brief, today's events and weather."),
    ("Documents", "📄", "Index your files for retrieval and see their status."),
    ("Settings", "⚙️", "Model and provider, cloud toggle, connections and voice."),
]


@st.cache_resource(show_spinner=False)
def get_client() -> OllamaClient:
    """One OllamaClient per session, so the rate-limit window stays stable across reruns."""
    return OllamaClient()


@st.cache_resource(show_spinner=False)
def get_graph() -> CopilotGraph:
    """One compiled CopilotGraph per session, reusing the cached client."""
    return CopilotGraph(client=get_client())


@st.cache_resource(show_spinner=False)
def get_indexer() -> DocumentIndexer:
    """One DocumentIndexer per session (owns the embedder + the SQLite vector store)."""
    return DocumentIndexer()


def render_sidebar_status() -> None:
    """Model name + live Ollama status. Rendered on every page, below Streamlit's auto nav."""
    settings = get_settings()
    with st.sidebar:
        st.markdown(f"### {APP_ICON} {APP_TITLE}")
        st.caption("Private, local-first desktop copilot — Team 4444")
        st.divider()
        st.markdown(f"**Model** · `{settings.ollama_model}`")
        try:
            health = get_client().check_health()
            status = health.get("status")
            if status == "ONLINE":
                st.success(f"● Ollama online · {health.get('latency_ms', 0):.0f} ms")
            elif status == "DEGRADED":
                st.warning(f"● Model `{health.get('model')}` not pulled")
                st.caption(f"Run `ollama pull {health.get('model')}`")
            else:
                st.error("● Ollama offline")
                st.caption("Start it with `ollama serve`")
        except Exception as exc:  # a health hiccup must never take a page down
            st.error("● Ollama status unavailable")
            st.caption(str(exc))
        st.divider()
        st.caption("Sprint 4 · mid-term baseline")
