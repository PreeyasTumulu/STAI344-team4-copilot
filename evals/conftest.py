"""Shared pytest setup for evals/ (Q-01, COP-33).

Tests that need a real model are marked `@pytest.mark.live`. They are skipped unless pytest
runs with `--live`, so CI (no Ollama) and local runs are explicit:

    python -m pytest evals/ -v            # unit tests only (what CI runs)
    python -m pytest evals/ -v --live     # also the real-model tests
"""
import pytest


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
