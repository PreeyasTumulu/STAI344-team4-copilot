"""COP-112: disk-encryption status in Settings. The system commands are mocked."""
import subprocess
import sys
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.privacy import disk_encryption as de  # noqa: E402

BDE = """Volume C: [Windows]
    Conversion Status:    {conversion}
    Percentage Encrypted: 100.0%
    Protection Status:    {protection}
"""


def fake_run(monkeypatch, stdout="", returncode=0, error=None):
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if error:
            raise error
        return subprocess.CompletedProcess(command, returncode, stdout, "")

    monkeypatch.setattr(subprocess, "run", run)
    return calls


@pytest.mark.parametrize("stdout, expected", [
    ("FileVault is On.\n", "on"),
    ("FileVault is On.\nEncryption in progress: Percent completed = 40\n", "on"),
    ("FileVault is Off.\n", "off"),
    ("something new\n", "unknown"),
])
def test_macos_reads_fdesetup(monkeypatch, stdout, expected):
    calls = fake_run(monkeypatch, stdout)
    assert de.status("darwin") == expected
    assert calls == [["fdesetup", "status"]]


@pytest.mark.parametrize("conversion, protection, expected", [
    ("Fully Encrypted", "Protection On", "on"),
    ("Fully Decrypted", "Protection Off", "off"),
    ("Fully Encrypted", "Protection Off", "off"),  # suspended: the key is stored in the clear
])
def test_windows_reads_manage_bde(monkeypatch, conversion, protection, expected):
    monkeypatch.setenv("SystemDrive", "C:")
    calls = fake_run(monkeypatch, BDE.format(conversion=conversion, protection=protection))
    assert de.status("win32") == expected
    assert calls == [["manage-bde", "-status", "C:"]]


def test_windows_without_admin_rights_is_unknown_not_off(monkeypatch):
    fake_run(monkeypatch, "ERROR: An attempt to access a required resource was denied.", returncode=5)
    assert de.status("win32") == "unknown"


@pytest.mark.parametrize("error", [FileNotFoundError("fdesetup"), subprocess.TimeoutExpired("fdesetup", 5)])
def test_a_failing_command_is_unknown(monkeypatch, error):
    fake_run(monkeypatch, error=error)
    assert de.status("darwin") == "unknown"


def test_other_systems_are_unknown_and_run_nothing(monkeypatch):
    calls = fake_run(monkeypatch)
    assert de.status("linux") == "unknown" and calls == []


@pytest.mark.parametrize("state, kind, text", [
    ("on", "success", "is on"), ("off", "warning", "is off"), ("unknown", "info", "Could not check")])
def test_settings_shows_the_status(monkeypatch, state, kind, text):
    st.cache_data.clear()
    monkeypatch.setattr(de, "status", lambda: state)
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "4_Settings.py"), default_timeout=30).run()
    assert not at.exception
    assert any(text in m.value for m in getattr(at, kind))
    if state == "off":
        assert any(de.how_to_enable() in m.value for m in at.warning)


@pytest.mark.parametrize("platform, shown", [("win32", True), ("linux", False)])
def test_the_administrator_hint_is_only_for_windows(monkeypatch, platform, shown):
    st.cache_data.clear()
    monkeypatch.setattr(de, "status", lambda: "unknown")
    monkeypatch.setattr(sys, "platform", platform)
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "4_Settings.py"), default_timeout=30).run()
    assert not at.exception
    (info,) = [m.value for m in at.info if "Could not check" in m.value]
    assert ("administrator" in info) is shown
