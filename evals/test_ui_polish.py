"""COP-122: first-run empty states, and theme colours that meet WCAG AA contrast."""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.components.theme import ACCENTS, STATUS  # noqa: E402

PAGES = ROOT / "app" / "pages"
DARK_BG = "#0F1117"


def _luminance(hex_colour: str) -> float:
    rgb = [int(hex_colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _mix(a: str, b: str, share: float) -> str:
    """CSS color-mix(in srgb, a share, b)."""
    pa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    pb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x * share + y * (1 - share)):02X}" for x, y in zip(pa, pb))


@pytest.mark.parametrize("name", list(ACCENTS))
def test_pill_text_meets_aa_in_light_mode(name):
    tok = ACCENTS[name]
    for text in (tok["accent"], STATUS["light"]["ok"], STATUS["light"]["warn"]):
        assert contrast(text, tok["accent_soft"]) >= 4.5, (name, text)


@pytest.mark.parametrize("name", list(ACCENTS))
def test_pill_text_meets_aa_in_dark_mode(name):
    pill = _mix(ACCENTS[name]["accent_dark"], DARK_BG, 0.18)
    for text in (ACCENTS[name]["accent_dark"], STATUS["dark"]["ok"], STATUS["dark"]["warn"]):
        assert contrast(text, pill) >= 4.5, (name, text)


def test_light_primary_colour_meets_aa_on_white():
    config = (ROOT / ".streamlit" / "config.toml").read_text()
    light = config.split("[theme.dark]")[0]
    primary = next(line.split('"')[1] for line in light.splitlines() if line.startswith("primaryColor"))
    assert contrast(primary, "#FFFFFF") >= 4.5


@pytest.fixture
def empty_workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path))


@pytest.mark.parametrize("page, expected", [
    ("6_Vendors.py", "No vendors yet"),
    ("5_Events.py", "No events yet"),
])
def test_empty_workspace_says_what_to_do_first(page, expected, empty_workspace):
    at = AppTest.from_file(str(PAGES / page), default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert any(expected in i.value for i in at.info)


def test_today_without_events_points_to_the_events_page(empty_workspace):
    at = AppTest.from_file(str(PAGES / "2_Today.py"), default_timeout=30).run()
    assert not at.exception, [e.message for e in at.exception]
    assert any("Create an event on the Events page" in c.value for c in at.caption)
