"""COP-92: Settings warns when Ollama is not limited to this laptop. No real network or commands."""
import contextlib
import socket
import subprocess
import sys
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.privacy import egress, ollama_exposure as oe  # noqa: E402

IFCONFIG = """lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384
\tinet 127.0.0.1 netmask 0xff000000
\tinet6 ::1 prefixlen 128
en0: flags=8863<UP,BROADCAST,SMART,RUNNING> mtu 1500
\tinet6 fe80::1c2a%en0 prefixlen 64 secured scopeid 0xb
\tinet 192.168.1.23 netmask 0xffffff00 broadcast 192.168.1.255
utun4: flags=8051<UP,POINTOPOINT,RUNNING,MULTICAST> mtu 1280
\tinet 100.101.102.103 --> 100.101.102.103 netmask 0xffffffff
"""
IP_ADDR = """1: lo    inet 127.0.0.1/8 scope host lo\\       valid_lft forever
2: eth0    inet 10.0.0.5/24 brd 10.0.0.255 scope global eth0\\       valid_lft forever
"""
IPCONFIG = """Wireless LAN adapter Wi-Fi:
   IPv4 Address. . . . . . . . . . . : 192.168.0.14
   Subnet Mask . . . . . . . . . . . : 255.255.255.0
   Default Gateway . . . . . . . . . : 192.168.0.1
"""


@pytest.mark.parametrize("output, expected", [
    (IFCONFIG, ["192.168.1.23", "100.101.102.103"]),
    (IP_ADDR, ["10.0.0.5"]),
    (IPCONFIG, ["192.168.0.14"]),
    ("", []),
])
def test_only_the_laptops_own_addresses_are_read(output, expected):
    assert oe.parse_addresses(output) == expected


@pytest.mark.parametrize("url", ["http://localhost:11434", "http://127.0.0.1:11434", "localhost:11434", "http://[::1]:11434"])
def test_localhost_only_gives_no_warning(url):
    assert oe.check(url, addresses=["192.168.1.23"], probe=lambda a, p: False) == []


@pytest.mark.parametrize("url, host", [
    ("http://192.168.1.50:11434", "192.168.1.50"), ("https://ollama.example.com", "ollama.example.com")])
def test_a_base_url_that_is_not_this_laptop_is_flagged(url, host):
    (warning,) = oe.check(url, addresses=[], probe=lambda a, p: False)
    assert "OLLAMA_BASE_URL" in warning and host in warning


def test_a_port_open_on_the_network_is_flagged_with_the_fix():
    asked = []
    (warning,) = oe.check("http://localhost:11500", addresses=["192.168.1.23", "100.101.102.103"],
                          probe=lambda a, p: asked.append((a, p)) or a == "192.168.1.23")
    assert asked == [("192.168.1.23", 11500), ("100.101.102.103", 11500)]
    assert "192.168.1.23:11500" in warning and "100.101.102.103" not in warning and "OLLAMA_HOST" in warning


def test_the_probe_sees_open_and_closed_ports_even_in_strict_local_mode(egress_gate):
    egress_gate.set_mode("strict_local")
    with socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        assert egress.own_port_open("127.0.0.1", port)
    assert not egress.own_port_open("127.0.0.1", port)
    assert egress_gate.read_log() == []


def test_a_tailscale_address_is_flagged_in_strict_local_mode(egress_gate, monkeypatch):
    # 100.64.0.0/10 is not a "private" range, so the normal gate would block the probe and hide this.
    egress_gate.set_mode("strict_local")
    monkeypatch.setattr(egress, "_is_own_address", lambda address: True)
    monkeypatch.setattr(egress.socket, "create_connection", lambda addr, timeout: contextlib.nullcontext())
    (warning,) = oe.check("http://localhost:11434", addresses=["100.101.102.103"], probe=egress.own_port_open)
    assert "100.101.102.103:11434" in warning


def test_the_probe_refuses_an_address_that_is_not_this_laptop(monkeypatch):
    monkeypatch.setattr(egress.socket, "create_connection", lambda *a, **k: pytest.fail("connected"))
    with pytest.raises(ValueError):
        egress.own_port_open("203.0.113.7", 11434)  # reserved for documentation, never a real host
    assert oe.check("http://localhost:11434", addresses=["203.0.113.7"], probe=egress.own_port_open) == []


def test_a_missing_command_means_no_addresses(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("ifconfig")))
    assert oe.own_addresses() == []


@pytest.mark.parametrize("warnings", [[], ["Ollama answers on `192.168.1.23:11434`"]])
def test_settings_shows_the_warning_only_when_there_is_one(warnings, monkeypatch):
    st.cache_data.clear()
    monkeypatch.setattr(oe, "check", lambda base_url: warnings)
    at = AppTest.from_file(str(ROOT / "app" / "pages" / "4_Settings.py"), default_timeout=30).run()
    assert not at.exception
    assert [w.value for w in at.warning if "Ollama answers" in w.value] == warnings
