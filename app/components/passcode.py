"""Passcode gate for phone access (COP-86, PRD M1).

The laptop opens the app without a passcode. Every other device (the phone over
`tailscale serve`, or anything else that reaches the server) must enter BICHOLIA_PASSCODE once
per browser session. app/main.py calls `require_passcode()` before `st.navigation`, so direct page
URLs, a refresh and a second tab all go through it: each of those is a new Streamlit session.

Why the check is more than "is the IP 127.0.0.1": `tailscale serve` is a reverse proxy on the
laptop, so the phone's requests reach Streamlit from 127.0.0.1 too. A request only counts as
local when the socket is loopback AND the Host header is a loopback name AND no proxy header
(X-Forwarded-For, Forwarded, Tailscale-User-*) is present. Headers can only make a request look
remote, never local, so a client cannot skip the gate by sending extra headers.

With no passcode set, remote devices are refused outright rather than let in.
"""
from __future__ import annotations

import hmac
import os
import time
from typing import Mapping, Optional

ENV_VAR = "BICHOLIA_PASSCODE"
MIN_LENGTH = 6
MAX_ATTEMPTS = 5
LOCKOUT_SECONDS = 300

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}
_PROXY_HEADERS = (
    "x-forwarded-for",
    "x-forwarded-host",
    "x-real-ip",
    "forwarded",
    "tailscale-user-login",
    "tailscale-user-name",
    "tailscale-headers-info",
)

# Failed attempts per client address, shared by all sessions in this server process, so a new
# tab does not reset the counter. {client_key: (failures, first_failure_ts)}
_failures: dict[str, tuple[int, float]] = {}


def _host_without_port(host: str) -> str:
    host = host.strip().lower()
    if host.startswith("["):  # [::1]:8501
        return host.split("]")[0] + "]"
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


def is_local_request(ip: Optional[str], headers: Mapping[str, str]) -> bool:
    """True only for a browser on the laptop itself, talking to Streamlit directly."""
    if ip is not None:  # Streamlit returns None for 127.0.0.1 and ::1
        return False
    lower = {k.lower(): v for k, v in headers.items()}
    if any(h in lower for h in _PROXY_HEADERS):
        return False
    host = lower.get("host")
    if host is None:  # AppTest and other in-process runs have no HTTP request at all
        return True
    return _host_without_port(host) in _LOOPBACK_HOSTS


def configured_passcode() -> Optional[str]:
    """The passcode from .env, or None if it is missing or too short to be useful."""
    code = (os.getenv(ENV_VAR) or "").strip()
    return code if len(code) >= MIN_LENGTH else None


def check_passcode(entered: str, client_key: str, now: Optional[float] = None) -> str:
    """Return "ok", "wrong" or "locked". Constant-time compare; 5 misses lock for 5 minutes."""
    now = time.time() if now is None else now
    failures, since = _failures.get(client_key, (0, now))
    if failures >= MAX_ATTEMPTS:
        if now - since < LOCKOUT_SECONDS:
            return "locked"
        failures, since = 0, now
    expected = configured_passcode()
    if expected is not None and hmac.compare_digest(entered.strip().encode(), expected.encode()):
        _failures.pop(client_key, None)
        return "ok"
    _failures[client_key] = (failures + 1, since if failures else now)
    return "locked" if failures + 1 >= MAX_ATTEMPTS else "wrong"


def _client_key(ip: Optional[str], headers: Mapping[str, str]) -> str:
    lower = {k.lower(): v for k, v in headers.items()}
    return lower.get("tailscale-user-login") or lower.get("x-forwarded-for") or ip or "proxied"


def require_passcode() -> None:
    """Stop the script run until this session has entered the passcode (remote devices only)."""
    import streamlit as st

    if st.session_state.get("passcode_ok"):
        return
    ip = st.context.ip_address
    if not isinstance(ip, str):  # None on loopback; a mock object under Streamlit's AppTest
        ip = None
    headers = dict(st.context.headers)
    if is_local_request(ip, headers):
        return

    st.title("Bicholia")
    if configured_passcode() is None:
        st.error(
            "Phone access is off: no passcode is set on the laptop. "
            f"Add {ENV_VAR} (at least {MIN_LENGTH} characters) to .env and restart the app."
        )
        st.stop()

    with st.form("passcode_form"):
        entered = st.text_input("Passcode", type="password")
        submitted = st.form_submit_button("Unlock")
    if submitted:
        result = check_passcode(entered, _client_key(ip, headers))
        if result == "ok":
            st.session_state["passcode_ok"] = True
            st.rerun()
        elif result == "locked":
            st.error("Too many wrong tries. Wait 5 minutes and try again.")
        else:
            st.error("Wrong passcode.")
    st.stop()
