"""Planner profile — persists preferences to ~/.bicholia/profile.json (COP-82)."""
import json
from pathlib import Path
from typing import Any

_PROFILE_PATH = Path.home() / ".bicholia" / "profile.json"

_DEFAULTS: dict[str, Any] = {
    "is_onboarded": False,
    "planner_name": "",
    "currency": "INR",
    "locale": "en-IN",
    "event_types": ["wedding", "corporate"],
    "accent": "Marigold",
    "widget_order": ["agenda", "countdowns", "payments", "vendors", "tasks"],
    "privacy_level": "ask",   # "local" | "ask" | "allow"
    # Client privacy notice and grievance contact (COP-109, DPDP Act s5, s8(10)).
    "business_name": "",
    "grievance_name": "",
    "grievance_email": "",
    "grievance_phone": "",
}


def load_profile() -> dict[str, Any]:
    if _PROFILE_PATH.exists():
        try:
            data = json.loads(_PROFILE_PATH.read_text())
            return {**_DEFAULTS, **data}
        except Exception:
            pass
    return dict(_DEFAULTS)


def save_profile(updates: dict[str, Any]) -> dict[str, Any]:
    _PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True)
    profile = load_profile()
    profile.update(updates)
    _PROFILE_PATH.write_text(json.dumps(profile, indent=2))
    return profile
