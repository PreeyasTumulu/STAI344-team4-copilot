"""Children's data (COP-121, DPDP s9): a minor needs a guardian and recorded consent, carries a badge
wherever they appear, and never reaches a cloud prompt.

Unit tests cover `core.privacy.minors`. AppTests cover the Privacy centre's People and guardians
panel and the Events page. The cloud test uses Megh's redaction (COP-96) on the real people register.
"""
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.components import profile, resources  # noqa: E402
from core.privacy import minors  # noqa: E402
from core.privacy.redact import people as redaction_people  # noqa: E402
from core.workspace import ConsentSource, Person, PersonRole, WorkspaceStore  # noqa: E402
from evals.test_redact import cloud_graph  # noqa: E402
from scripts.seed_workspace import seed_workspace  # noqa: E402

SETTINGS = str(ROOT / "app" / "pages" / "4_Settings.py")
EVENTS = str(ROOT / "app" / "pages" / "5_Events.py")
AGREED = datetime(2026, 12, 1, 10, 0)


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


def minor(**fields):
    return Person(**{"name": "Ira Shah", "role": PersonRole.GUEST, "is_minor": True, **fields})


# ------------------------------------------------------------------ the rule


def test_adults_need_nothing_extra():
    assert minors.problems(Person(name="Priya Mehta")) == []


def test_a_minor_needs_a_guardian_and_the_guardians_consent():
    found = minors.problems(minor())
    assert found == ["a guardian's name", "a way to reach the guardian (phone or email)",
                     "how the guardian gave consent", "when the guardian gave consent"]


def test_a_typed_guardian_with_consent_is_enough():
    ok = minor(guardian_name="Neha Shah", guardian_contact="+91 98200 11111",
               consent_source=ConsentSource.FORM, consent_given_at=AGREED)
    assert minors.problems(ok) == []


def test_a_linked_guardian_must_be_an_adult_in_the_register_who_has_not_withdrawn(store):
    agreed = {"consent_source": ConsentSource.EMAIL, "consent_given_at": AGREED}
    assert minors.problems(minor(guardian_id="per_kapoor_sunita", **agreed), store) == []
    assert minors.problems(minor(guardian_id="per_nobody", **agreed), store) == [
        "the guardian picked is not in the register"]
    assert minors.problems(minor(guardian_id="per_guest_aria", **agreed), store) == [
        "the guardian is also marked as a minor"]
    assert minors.problems(minor(guardian_id="per_guest_kabir", **agreed), store) == [
        "the guardian has withdrawn their consent"]


def test_the_seeded_minor_is_complete(store):
    aria = store.get_person("per_guest_aria")
    assert aria.is_minor and minors.problems(aria, store) == []


def test_badges_and_labels(store):
    assert minors.label(store.get_person("per_guest_aria")) == "Aria Kapoor · 🧒 Minor"
    assert minors.badges(store.get_person("per_guest_kabir")) == [minors.WITHDRAWN_BADGE]
    assert minors.badges(store.get_person("per_kapoor_sunita")) == []


def test_text_naming_a_minor_is_found_by_full_or_first_name_but_not_by_surname(store):
    people = store.list_people()
    assert minors.minors_named_in("Kids' cake for Aria", people) == ["Aria Kapoor"]
    assert minors.minors_named_in("ARIA KAPOOR cuts the cake", people) == ["Aria Kapoor"]
    assert minors.minors_named_in("Sunita Kapoor's speech", people) == []
    assert minors.minors_named_in("Malaria kit", people) == []   # whole words only


# ------------------------------------------------------------------ cloud prompts (with COP-96)


def test_a_minor_from_the_register_never_reaches_a_cloud_prompt(store, egress_gate):
    egress_gate.record("groq", "always")
    names = redaction_people(store)
    assert any(p.name == "Aria Kapoor" and p.is_minor for p in names)

    sent = []
    state = cloud_graph(sent, ["ok"], people_list=names).run("Plan a kids menu for Aria Kapoor")
    assert sent == []                                   # nothing left the laptop
    assert "marked as a minor" in state["final_response"]


def test_the_guardian_can_still_be_discussed_with_a_cloud_model_redacted(store, egress_gate):
    egress_gate.record("groq", "always")
    sent = []
    cloud_graph(sent, ["ok"], people_list=redaction_people(store)).run("Call Sunita Kapoor about the cake")
    assert sent and all("Sunita Kapoor" not in body for body in sent)


# ------------------------------------------------------------------ the pages


def _add_person(at, **values):
    for key, value in values.items():
        widget_key = f"person_{key}"
        if key in ("name", "email", "phone", "guardian_name", "guardian_contact"):
            at.text_input(key=widget_key).set_value(value)
        elif key == "is_minor":
            at.checkbox(key=widget_key).set_value(value)
        elif key == "consent_date":
            at.date_input(key=widget_key).set_value(value)
        else:
            at.selectbox(key=widget_key).set_value(value)
    next(b for b in at.button if b.label == "Save person").click().run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def test_privacy_centre_lists_people_with_badges(store):
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert "People and guardians" in [h.value for h in at.subheader]
    shown = " ".join(m.value for m in at.markdown)
    assert "Aria Kapoor · 🧒 Minor" in shown and "Kabir Sharma · ⛔ Consent withdrawn" in shown


def test_a_minor_without_a_guardian_is_not_saved(store):
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    _add_person(at, name="Ira Shah", is_minor=True)
    assert any("Not saved" in e.value and "a guardian's name" in e.value for e in at.error)
    assert not [p for p in WorkspaceStore().list_people() if p.name == "Ira Shah"]


def test_a_minor_with_a_guardian_and_consent_is_saved_and_blocked_from_the_cloud(store):
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    _add_person(at, name="Ira Shah", is_minor=True, guardian="per_kapoor_sunita",
                consent_source="form", consent_date=AGREED.date())
    saved = [p for p in WorkspaceStore().list_people() if p.name == "Ira Shah"]
    assert len(saved) == 1 and saved[0].is_minor and saved[0].guardian_name == "Sunita Kapoor"
    assert any(p.name == "Ira Shah" and p.is_minor for p in redaction_people(WorkspaceStore()))


def test_events_page_shows_people_and_badges_a_timeline_item_naming_a_minor(store):
    from core.workspace.models import TimelineItem

    event_id = store.get_person("per_guest_aria").event_id
    store.create_timeline_item(TimelineItem(event_id=event_id, time="18:00", title="Aria cuts the cake"))
    at = AppTest.from_file(EVENTS, default_timeout=30)
    at.session_state["selected_event_id"] = event_id
    at.run()
    # The page opens on the board; the People tab is in the event's detail view.
    view = next(r for r in at.radio if "📑 Event Details" in r.options)
    view.set_value("📑 Event Details").run()
    assert not at.exception, [e.message for e in at.exception]
    shown = " ".join(m.value for m in at.markdown)
    assert "Aria Kapoor · 🧒 Minor" in shown
    assert any("🧒 Minor: Aria Kapoor" in c.value for c in at.caption)
