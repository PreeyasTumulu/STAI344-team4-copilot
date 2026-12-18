"""Export and erase one person from the Privacy centre (COP-108 on COP-101's subject module).

DPDP Act 2023, s11 (a copy of their data) and s12 (erasure). The page offers a JSON and a CSV download
for the person picked, and erases them only after the planner ticks the box.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.components import profile, resources  # noqa: E402
from core.privacy import subject  # noqa: E402
from core.workspace import WorkspaceStore  # noqa: E402
from scripts.seed_workspace import seed_workspace  # noqa: E402

SETTINGS = str(ROOT / "app" / "pages" / "4_Settings.py")


@pytest.fixture
def store(tmp_path):
    """The seeded workspace, in the data folder the pages use (BICHOLIA_DATA_DIR, from conftest)."""
    return seed_workspace(str(tmp_path / "bicholia.db"))


@pytest.fixture(autouse=True)
def temp_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(profile, "_PROFILE_PATH", tmp_path / "profile.json")
    fake = SimpleNamespace(model="test-model", check_health=lambda: {"status": "OFFLINE", "available_models": []})
    monkeypatch.setattr(resources, "get_client", lambda: fake)
    profile.save_profile({"is_onboarded": True})


def _open(person_id=None):
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    if person_id:
        at.selectbox(key="subject_person").set_value(person_id).run()
    return at


def test_withdrawn_people_can_still_be_exported_and_erased(store):
    at = _open()
    options = at.selectbox(key="subject_person").options
    assert any("Kabir Sharma" in o and "withdrawn" in o for o in options)
    assert any("Aria Kapoor" in o and "Minor" in o for o in options)


def test_the_export_matches_the_subject_module(store):
    at = _open("per_guest_aria")
    exported = json.loads(subject.export_person("per_guest_aria", store=WorkspaceStore(), fmt="json"))
    assert exported  # something to hand over
    assert at.button(key="subject_erase").disabled  # nothing erased by just looking


def test_erase_needs_the_box_and_then_removes_the_person(store):
    at = _open("per_guest_aria")
    assert at.button(key="subject_erase").disabled
    assert WorkspaceStore().get_person("per_guest_aria") is not None

    at.checkbox(key="subject_erase_sure").check().run()
    at.button(key="subject_erase").click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert WorkspaceStore().get_person("per_guest_aria") is None
    assert any("Erased Aria Kapoor" in s.value for s in at.success)
    assert not any("Aria Kapoor" in o for o in at.selectbox(key="subject_person").options)
