"""Passcode rule for phone access (COP-86).

Local = loopback socket + loopback Host + no proxy headers. Everything else needs the passcode.
"""
import sys
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.components import passcode  # noqa: E402
from app.components.passcode import check_passcode, is_local_request  # noqa: E402


@pytest.fixture(autouse=True)
def _reset(monkeypatch):
    passcode._failures.clear()
    monkeypatch.setenv(passcode.ENV_VAR, "mehta-2026")
    yield
    passcode._failures.clear()


@pytest.mark.parametrize("host", ["localhost:8501", "127.0.0.1:8501", "[::1]:8501", "localhost"])
def test_laptop_browser_is_local(host):
    assert is_local_request(None, {"Host": host})


def test_in_process_run_without_headers_is_local():
    assert is_local_request(None, {})


def test_lan_device_is_remote():
    assert not is_local_request("192.168.1.23", {"Host": "192.168.1.10:8501"})


def test_tailscale_serve_is_remote_even_though_socket_is_loopback():
    # tailscale serve proxies from 127.0.0.1, so ip_address is None; the headers give it away.
    headers = {
        "Host": "megh-mbp.tail1234.ts.net",
        "X-Forwarded-For": "100.101.102.103",
        "Tailscale-User-Login": "megh@example.com",
    }
    assert not is_local_request(None, headers)


@pytest.mark.parametrize("header", ["X-Forwarded-For", "Forwarded", "X-Real-IP", "Tailscale-User-Login"])
def test_any_proxy_header_makes_it_remote(header):
    assert not is_local_request(None, {"Host": "localhost:8501", header: "x"})


def test_non_loopback_host_through_loopback_socket_is_remote():
    assert not is_local_request(None, {"Host": "megh-mbp.tail1234.ts.net"})


def test_headers_cannot_make_a_remote_ip_local():
    assert not is_local_request("100.64.0.5", {"Host": "localhost:8501"})


def test_right_passcode_unlocks():
    assert check_passcode("mehta-2026", "phone") == "ok"
    assert check_passcode(" mehta-2026 ", "phone") == "ok"


def test_wrong_passcode_then_lockout():
    for _ in range(passcode.MAX_ATTEMPTS - 1):
        assert check_passcode("guess", "phone", now=1000) == "wrong"
    assert check_passcode("guess", "phone", now=1000) == "locked"
    # Even the right code is refused while locked.
    assert check_passcode("mehta-2026", "phone", now=1001) == "locked"
    # After the lockout it works again.
    assert check_passcode("mehta-2026", "phone", now=1000 + passcode.LOCKOUT_SECONDS + 1) == "ok"


def test_lockout_is_per_client():
    for _ in range(passcode.MAX_ATTEMPTS):
        check_passcode("guess", "phone-a", now=1000)
    assert check_passcode("mehta-2026", "phone-b", now=1001) == "ok"


def test_short_or_missing_passcode_never_unlocks(monkeypatch):
    monkeypatch.setenv(passcode.ENV_VAR, "123")
    assert passcode.configured_passcode() is None
    assert check_passcode("123", "phone") == "wrong"
    monkeypatch.delenv(passcode.ENV_VAR)
    assert check_passcode("", "phone") == "wrong"


def test_streamlit_listens_on_localhost_only():
    import tomllib

    cfg = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())
    assert cfg["server"]["address"] == "127.0.0.1"


# --------------------------------------------------------------------------- the app itself


def _remote(monkeypatch):
    monkeypatch.setattr(passcode, "is_local_request", lambda ip, headers: False)


def _app(tmp_path, monkeypatch):
    from app.components import profile

    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(profile, "_PROFILE_PATH", tmp_path / "profile.json")  # never the real one
    return AppTest.from_file(str(ROOT / "app" / "main.py"), default_timeout=30)


def test_in_process_run_is_treated_as_the_laptop(tmp_path, monkeypatch):
    # No patching: AppTest has no HTTP request, like a browser on the laptop.
    at = _app(tmp_path, monkeypatch).run()
    assert not at.exception
    assert "Passcode" not in [t.label for t in at.text_input]


def test_remote_session_sees_only_the_passcode_form(tmp_path, monkeypatch):
    _remote(monkeypatch)
    at = _app(tmp_path, monkeypatch).run()
    assert not at.exception
    assert [t.label for t in at.text_input] == ["Passcode"]
    assert "passcode_ok" not in at.session_state


def test_remote_session_unlocks_with_the_right_passcode(tmp_path, monkeypatch):
    _remote(monkeypatch)
    at = _app(tmp_path, monkeypatch).run()
    at.text_input[0].input("mehta-2026")
    at.button[0].click().run()
    assert not at.exception
    assert at.session_state["passcode_ok"] is True
    assert "Passcode" not in [t.label for t in at.text_input]


def test_remote_session_stays_locked_with_a_wrong_passcode(tmp_path, monkeypatch):
    _remote(monkeypatch)
    at = _app(tmp_path, monkeypatch).run()
    at.text_input[0].input("nope-nope")
    at.button[0].click().run()
    assert "passcode_ok" not in at.session_state
    assert any("Wrong passcode" in e.value for e in at.error)


def test_remote_without_a_configured_passcode_is_refused(tmp_path, monkeypatch):
    _remote(monkeypatch)
    monkeypatch.delenv(passcode.ENV_VAR)
    at = _app(tmp_path, monkeypatch).run()
    assert not at.text_input
    assert any("Phone access is off" in e.value for e in at.error)
