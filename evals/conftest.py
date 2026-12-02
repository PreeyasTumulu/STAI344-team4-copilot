"""Shared pytest setup for evals/ (Q-01, COP-33).

Tests that need a real model are marked `@pytest.mark.live`. They are skipped unless pytest
runs with `--live`, so CI (no Ollama) and local runs are explicit:

    python -m pytest evals/ -v            # unit tests only (what CI runs)
    python -m pytest evals/ -v --live     # also the real-model tests

Before collecting anything it checks that requirements.txt is installed (COP-73), so a
missing package gives one clear message instead of a page of ModuleNotFoundErrors.
"""
import importlib.util

import pytest

# Import name of each package in requirements.txt that the tests import.
REQUIRED_MODULES = {
    "streamlit": "streamlit",
    "pyarrow": "pyarrow",
    "requests": "requests",
    "yaml": "pyyaml",
    "dotenv": "python-dotenv",
    "pydantic": "pydantic",
    "pydantic_settings": "pydantic-settings",
    "fitz": "pymupdf",
    "pypdf": "pypdf",
    "numpy": "numpy",
    "langgraph": "langgraph",
    "langchain_core": "langchain-core",
    "pydantic_ai": "pydantic-ai-slim",
    "google_auth_oauthlib": "google-auth-oauthlib",
}


def missing_packages() -> list:
    return sorted(pkg for mod, pkg in REQUIRED_MODULES.items() if importlib.util.find_spec(mod) is None)


def pytest_sessionstart(session):
    missing = missing_packages()
    if missing:
        pytest.exit(
            "Missing packages: " + ", ".join(missing) + ".\n"
            "Run the tests from the project venv. Create it with scripts/dev_setup.ps1 (Windows) "
            "or scripts/dev_setup.sh (macOS/Linux), see docs/setup.md.",
            returncode=4,
        )


def pytest_addoption(parser):
    parser.addoption("--live", action="store_true", default=False, help="run tests that call a real model")


def pytest_configure(config):
    config.addinivalue_line("markers", "live: needs a real model (Ollama or cloud); skipped unless --live")


def pytest_collection_modifyitems(config, items):
    if config.getoption("--live"):
        return
    skip_live = pytest.mark.skip(reason="needs a real model; run with --live")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip_live)


@pytest.fixture(autouse=True)
def egress_gate(tmp_path, monkeypatch):
    """Every test gets its own egress gate (COP-61) in a temporary folder, so no test reads the
    developer's privacy.json or writes to data/egress_log.jsonl. Tests can use it directly."""
    from core.privacy import egress

    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path))
    gate = egress.configure(tmp_path)
    yield gate
    egress.configure(None)
