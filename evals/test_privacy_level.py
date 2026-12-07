"""The onboarding privacy choice must reach the egress gate (COP-82 / COP-61)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.components import profile
from core.privacy.egress import EgressDenied

MAIN = Path(__file__).resolve().parents[1] / "app" / "main.py"


def open_app():
    at = AppTest.from_file(str(MAIN), default_timeout=30).run()
    assert not at.exception


@pytest.fixture(autouse=True)
def temp_profile(tmp_path, monkeypatch):
    monkeypatch.setattr(profile, "_PROFILE_PATH", tmp_path / "profile.json")


def test_local_only_blocks_every_outside_call_and_can_be_undone(egress_gate):
    profile.save_profile({"is_onboarded": True, "privacy_level": "local"})
    open_app()
    with pytest.raises(EgressDenied):
        egress_gate.check("open-meteo", url="https://api.open-meteo.com/v1/forecast", purpose="weather",
                          payload_summary="a city", contains_user_data=False)

    profile.save_profile({"privacy_level": "ask"})
    open_app()
    assert egress_gate.settings()["mode"] == "ask"


def test_rerunning_the_wizard_does_not_unblock_before_a_new_choice(egress_gate):
    egress_gate.set_mode("strict_local")
    profile.save_profile({"is_onboarded": False, "privacy_level": "ask"})
    open_app()
    assert egress_gate.settings()["mode"] == "strict_local"
