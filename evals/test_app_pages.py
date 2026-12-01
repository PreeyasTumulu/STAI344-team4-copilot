"""Smoke tests for the Streamlit app (COP-73).

Every page in app/pages/ (and the home page) must load without an exception against the
seeded demo workspace. The workspace and vector databases go to a temporary folder through
BICHOLIA_DATA_DIR, so the tests never touch data/. No model is needed: with Ollama offline
the sidebar just shows "Ollama offline".
"""
import os
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.seed_workspace import seed_workspace  # noqa: E402

PAGES = [ROOT / "app" / "main.py"] + sorted((ROOT / "app" / "pages").glob("*.py"))


@pytest.fixture(scope="module")
def seeded_data_dir(tmp_path_factory):
    data_dir = tmp_path_factory.mktemp("bicholia_data")
    seed_workspace(str(data_dir / "bicholia.db"))
    return data_dir


@pytest.mark.parametrize("page", PAGES, ids=lambda p: p.name)
def test_page_loads_without_exception(page, seeded_data_dir, monkeypatch):
    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(seeded_data_dir))
    at = AppTest.from_file(str(page), default_timeout=30).run()
    assert not at.exception, f"{page.name} raised: {[e.message for e in at.exception]}"
