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

APP_TITLE = "Bicholia"
APP_ICON = "💍"

# (label, icon, one-line description) — single source for the home page cards and nav copy.
PAGES = [
    ("Chat", "💬", "Ask Bicholia — event-scoped assistant, vendor tools, and document RAG."),
    ("Events", "🎉", "Events board by stage, budgets, vendor assignments, and checklists."),
    ("Vendors", "🤝", "Vendor directory by category, ratings, custom fields, and assignments."),
    ("Today", "📅", "Morning brief, upcoming events, and payments due."),
    ("Documents", "📄", "Per-event contracts, quotes, floor plans, and RAG search."),
    ("Settings", "⚙️", "Model and provider, cloud toggle, custom fields, and voice."),
]


def get_workspace_store():
    """Returns the local WorkspaceStore instance."""
    from core.workspace.store import WorkspaceStore
    return WorkspaceStore()


def selected_model() -> str:
    """The chat model in effect: the Settings-page session choice, else the configured default."""
    return st.session_state.get("selected_model") or get_settings().ollama_model


def cloud_on() -> bool:
    """Whether the Settings-page session cloud toggle is on (session only; .env is authoritative)."""
    return bool(st.session_state.get("cloud_enabled_session", False))


@st.cache_resource(show_spinner=False)
def _client_for(model: str) -> OllamaClient:
    """One OllamaClient per distinct model, so switching models in Settings rebuilds it once
    and the rate-limit window stays stable across reruns."""
    return OllamaClient(model_name=model)


def get_client() -> OllamaClient:
    """Cached OllamaClient for the currently selected model."""
    return _client_for(selected_model())


@st.cache_resource(show_spinner=False)
def _graph_for(model: str) -> CopilotGraph:
    return CopilotGraph(client=_client_for(model))


def get_graph() -> CopilotGraph:
    """Cached CopilotGraph for the currently selected model, reusing its cached client."""
    return _graph_for(selected_model())


@st.cache_resource(show_spinner=False)
def get_indexer() -> DocumentIndexer:
    """One DocumentIndexer per session (owns the embedder + the SQLite vector store)."""
    return DocumentIndexer()


def render_sidebar_status() -> None:
    """Model name + live Ollama status. Rendered on every page, below Streamlit's auto nav."""
    with st.sidebar:
        st.markdown(f"### {APP_ICON} {APP_TITLE}")
        st.caption("Private, local-first desktop copilot — Team 4444")
        st.divider()
        st.markdown(f"**Model** · `{selected_model()}`")
        if cloud_on():
            st.caption("☁️ Cloud models ON (session) — prompts may leave this machine")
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
