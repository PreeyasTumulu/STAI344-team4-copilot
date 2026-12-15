"""COP-109: grievance contact and the client privacy notice (DPDP Act 2023 s5, s8(10), s13).

Unit tests cover the notice text, its version ID, the register and the PDFs. AppTests cover the
onboarding wizard and the Settings section. The autouse `egress_gate` fixture in conftest points
BICHOLIA_DATA_DIR at a temp folder, so the notice register never touches the real data folder.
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
from core.privacy import retention  # noqa: E402
from core.privacy.notice import (  # noqa: E402
    NoticeRegister,
    missing_fields,
    notice_pdf,
    notice_text,
    notice_version,
)

ONBOARDING = str(ROOT / "app" / "pages" / "0_Onboarding.py")
SETTINGS = str(ROOT / "app" / "pages" / "4_Settings.py")

CONTACT = {
    "business_name": "Mehta Events",
    "grievance_name": "Priya Mehta",
    "grievance_email": "privacy@mehta-events.example",
    "grievance_phone": "+91 98765 43210",
}


def planner(**overrides):
    return {"privacy_level": "ask", **CONTACT, **overrides}


@pytest.fixture(autouse=True)
def temp_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(profile, "_PROFILE_PATH", tmp_path / "profile.json")


@pytest.fixture
def offline_client(monkeypatch):
    fake = SimpleNamespace(model="test-model", check_health=lambda: {"status": "OFFLINE", "available_models": []})
    monkeypatch.setattr(resources, "get_client", lambda: fake)
    return fake


# ------------------------------------------------------------------ notice text


def test_missing_fields_needs_business_contact_and_a_way_to_reach_them():
    assert set(missing_fields({})) == {"Business name", "Grievance contact name",
                                      "Grievance contact email or phone"}
    assert missing_fields(planner(grievance_phone="")) == []      # email alone is enough
    assert missing_fields(planner(grievance_email="")) == []      # phone alone is enough
    assert missing_fields(planner(grievance_email=" ", grievance_phone="")) == [
        "Grievance contact email or phone"]


def test_english_notice_has_every_item_dpdp_asks_for():
    text = notice_text(planner(), "en")
    assert text.splitlines()[0] == "Privacy notice from Mehta Events"
    for heading in ("1. What we collect", "2. Why we collect it", "3. Who receives it",
                    "4. How long we keep it", "5. Your rights", "6. Complaints"):
        assert heading in text
    assert "Google" in text
    assert "Priya Mehta" in text and "privacy@mehta-events.example" in text and "+91 98765 43210" in text
    assert "withdraw your consent" in text
    assert "Data Protection Board of India" in text
    assert text.rstrip().endswith(notice_version(planner()))


def test_cloud_ai_is_named_only_when_the_planner_allows_it():
    assert "Groq or OpenRouter" in notice_text(planner(privacy_level="ask"), "en")
    assert "Groq or OpenRouter" in notice_text(planner(privacy_level="allow"), "en")
    local = notice_text(planner(privacy_level="local"), "en")
    assert "Groq" not in local and "No AI service outside our laptop" in local
    assert "Groq" not in notice_text(planner(privacy_level="local"), "hi")


def test_retention_days_are_stated_when_set():
    assert "erase your data 30 days after your event" in notice_text(planner(retention_days=30), "en")
    assert "once your event is over" in notice_text(planner(), "en")
    assert "30 दिन बाद" in notice_text(planner(retention_days=30), "hi")


def test_hindi_notice_is_in_devanagari_with_the_same_contact():
    text = notice_text(planner(), "hi")
    assert text.splitlines()[0] == "Mehta Events की ओर से गोपनीयता सूचना"
    assert any("ऀ" <= ch <= "ॿ" for ch in text)
    assert "Priya Mehta" in text and "privacy@mehta-events.example" in text
    assert "भारतीय डेटा संरक्षण बोर्ड" in text
    assert text.count("\n\n") == notice_text(planner(), "en").count("\n\n")  # same sections


def test_unknown_language_is_refused():
    with pytest.raises(ValueError):
        notice_text(planner(), "fr")


def test_version_is_stable_and_changes_with_the_wording():
    v1 = notice_version(planner())
    assert v1 == notice_version(planner())
    assert v1.startswith("v1-") and len(v1) == len("v1-") + 8
    assert notice_version(planner(grievance_email="new@mehta-events.example")) != v1
    assert notice_version(planner(privacy_level="local")) != v1
    assert notice_version(planner(currency="USD")) == v1   # fields the notice doesn't use


# ------------------------------------------------------------------ register


def test_register_records_each_version_once(tmp_path):
    register = NoticeRegister()
    assert register.path.parent == tmp_path      # BICHOLIA_DATA_DIR from conftest
    assert register.latest() is None
    first = register.record(planner())
    again = register.record(planner())
    assert again == first
    assert len(register.all()) == 1
    assert first["grievance_contact"]["email"] == "privacy@mehta-events.example"
    assert first["cloud_ai_named"] is True

    second = register.record(planner(grievance_phone="+91 90000 00000"))
    assert second["version"] != first["version"]
    assert register.latest() == second
    assert register.get(first["version"]) == first
    saved = json.loads(register.path.read_text(encoding="utf-8"))
    assert [n["version"] for n in saved["notices"]] == [first["version"], second["version"]]


# ------------------------------------------------------------------ PDF


def _pdf_text(data: bytes) -> tuple:
    import pymupdf

    doc = pymupdf.open("pdf", data)
    text = " ".join(" ".join(page.get_text().split()) for page in doc)  # undo line wrapping
    fonts = {font[3] for page in doc for font in page.get_fonts()}
    doc.close()
    return text, fonts


def test_english_pdf_holds_the_notice():
    data = notice_pdf(planner(), "en")
    assert data.startswith(b"%PDF")
    text, _ = _pdf_text(data)
    assert "Privacy notice from Mehta Events" in text
    assert "Data Protection Board of India" in text
    assert notice_version(planner()) in text


def test_hindi_pdf_embeds_a_devanagari_font():
    data = notice_pdf(planner(), "hi")
    assert data.startswith(b"%PDF")
    text, fonts = _pdf_text(data)
    assert any("devanagari" in name.lower() or "deva" in name.lower() for name in fonts), fonts
    assert any("\u0900" <= ch <= "\u097f" for ch in text)
    assert "Priya Mehta" in text


# ------------------------------------------------------------------ onboarding


def _fill_onboarding(at: AppTest, **contact):
    at.text_input[0].set_value("Priya Mehta")   # Your name
    for key, value in contact.items():
        at.text_input(key=key).set_value(value)
    at.button[0].click().run()


def test_onboarding_saves_the_business_and_grievance_contact():
    at = AppTest.from_file(ONBOARDING, default_timeout=30).run()
    assert not at.exception
    _fill_onboarding(at, **CONTACT)
    assert not at.exception, [e.message for e in at.exception]
    assert not at.error, [e.value for e in at.error]
    saved = profile.load_profile()
    assert saved["is_onboarded"] is True
    assert {k: saved[k] for k in CONTACT} == CONTACT


def test_onboarding_asks_for_a_way_to_reach_the_grievance_contact():
    at = AppTest.from_file(ONBOARDING, default_timeout=30).run()
    _fill_onboarding(at, business_name="Mehta Events", grievance_name="Priya Mehta")
    assert at.error and "Grievance contact email or phone" in at.error[0].value
    assert profile.load_profile()["is_onboarded"] is False


# ------------------------------------------------------------------ settings


def test_settings_asks_for_the_contact_before_showing_a_notice(offline_client):
    profile.save_profile({"is_onboarded": True})
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("Add these to show your clients' privacy notice" in w.value for w in at.warning)
    assert NoticeRegister().latest() is None


def test_settings_shows_the_notice_in_english_and_hindi_and_records_its_version(offline_client):
    profile.save_profile({"is_onboarded": True, **CONTACT})
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]

    version = notice_version({**profile.load_profile(), "retention_days": retention.get_days()})
    assert NoticeRegister().latest()["version"] == version
    notices = [c.value for c in at.code if "Privacy notice from" in c.value]
    assert notices and notices[0].startswith("Privacy notice from Mehta Events")
    assert any(version in c.value for c in at.caption)

    at.radio(key="notice_lang").set_value("hi").run()
    assert not at.exception, [e.message for e in at.exception]
    assert any(c.value.startswith("Mehta Events की ओर से गोपनीयता सूचना") for c in at.code)
    assert len(NoticeRegister().all()) == 1    # switching language is the same notice


def test_settings_saves_a_changed_contact_and_records_a_new_version(offline_client):
    profile.save_profile({"is_onboarded": True, **CONTACT})
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    first = NoticeRegister().latest()["version"]

    at.text_input(key="settings_grievance_phone").set_value("+91 90000 00000")
    next(b for b in at.button if b.label == "Save contact").click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert profile.load_profile()["grievance_phone"] == "+91 90000 00000"
    at.run()
    assert NoticeRegister().latest()["version"] != first


# ------------------------------------------------------------------ privacy centre (COP-108)


def _subheaders(at):
    return [h.value for h in at.subheader]


def test_settings_groups_the_privacy_panels_under_the_privacy_centre(offline_client):
    profile.save_profile({"is_onboarded": True, **CONTACT})
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("Privacy centre" in h.value for h in at.header)
    names = _subheaders(at)
    centre = ["Data retention", "Client privacy notice", "People and guardians", "Disk encryption", "Records"]
    positions = [names.index(n) for n in centre]
    assert positions == list(range(positions[0], positions[0] + len(centre)))  # together, in this order
    assert names.index("Connections") < positions[0] < names.index("Appearance")


def test_the_notice_states_the_retention_setting_and_follows_a_change(offline_client):
    retention.set_days(30)
    profile.save_profile({"is_onboarded": True, **CONTACT})
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("erase your data 30 days after your event" in c.value for c in at.code)
    first = NoticeRegister().latest()

    next(s for s in at.selectbox if s.label == "Delete event data").set_value(180).run()
    assert not at.exception, [e.message for e in at.exception]
    assert retention.get_days() == 180
    assert any("erase your data 180 days after your event" in c.value for c in at.code)
    latest = NoticeRegister().latest()
    assert latest["version"] != first["version"] and latest["retention_days"] == 180


def test_the_notice_says_once_the_event_is_over_when_data_is_never_deleted(offline_client):
    retention.set_days(None)
    profile.save_profile({"is_onboarded": True, **CONTACT})
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    notice = next(c.value for c in at.code if "Privacy notice from" in c.value)
    assert "once your event is over" in notice and "days after your event" not in notice


def test_records_point_to_the_egress_log_and_the_breach_runbook(offline_client):
    profile.save_profile({"is_onboarded": True})
    at = AppTest.from_file(SETTINGS, default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("Egress log" in c.value for c in at.caption)   # page_link falls back outside navigation
    if (ROOT / "docs" / "breach-response.md").exists():
        assert any("Breach-response runbook" in e.label for e in at.expander)
    else:
        assert any("breach-response runbook will show here" in c.value for c in at.caption)
