"""Is Ollama reachable from outside this laptop? (COP-92, follow-up of COP-86)

Ollama has no authentication. `OLLAMA_HOST=0.0.0.0`, a common tip online, opens it to everyone on
the same network. `check()` looks at two things and returns the warnings Settings shows:

1. `OLLAMA_BASE_URL` points at something other than this laptop, so prompts leave it.
2. The Ollama port answers on one of this laptop's own network addresses, so others can use it.

The laptop's addresses come from the operating system (`ifconfig`, `ip` or `ipconfig`). The probe
only opens and closes a connection to this laptop itself (`egress.own_port_open`). IPv4 only:
`OLLAMA_HOST=::` is not noticed.
"""
from __future__ import annotations

import ipaddress
import re
import subprocess
import sys
from typing import Callable, List, Optional
from urllib.parse import urlparse

from core.privacy import egress

DEFAULT_PORT = 11434
_IPV4 = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")


def is_loopback(host: Optional[str]) -> bool:
    if not host:
        return False
    host = host.strip("[]").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _commands() -> List[List[str]]:
    if sys.platform == "win32":
        return [["ipconfig"]]
    return [["ip", "-4", "-o", "addr"], ["ifconfig"]] if sys.platform.startswith("linux") else [["ifconfig"]]


def parse_addresses(output: str) -> List[str]:
    """This machine's non-loopback IPv4 addresses from `ifconfig`, `ip addr` or `ipconfig` output.
    Only address lines count, so masks, broadcast addresses and gateways are left out."""
    found: List[str] = []
    for line in output.splitlines():
        if not re.search(r"\binet\b|IPv4", line):
            continue
        match = _IPV4.search(line)  # the first address on the line is the machine's own
        if not match:
            continue
        try:
            ip = ipaddress.ip_address(match.group(0))
        except ValueError:
            continue
        if not (ip.is_loopback or ip.is_unspecified) and str(ip) not in found:
            found.append(str(ip))
    return found


def own_addresses() -> List[str]:
    for command in _commands():
        try:
            out = subprocess.run(command, capture_output=True, text=True, timeout=3, check=True).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        return parse_addresses(out)
    return []


def check(base_url: str, addresses: Optional[List[str]] = None,
          probe: Callable[[str, int], bool] = egress.own_port_open) -> List[str]:
    """Warnings to show in Settings. Empty when Ollama is only reachable from this laptop."""
    parsed = urlparse(base_url if "://" in base_url else f"http://{base_url}")
    warnings: List[str] = []
    local = is_loopback(parsed.hostname)
    if not local:
        warnings.append(
            f"`OLLAMA_BASE_URL` points to `{parsed.hostname}`, not this laptop. Your prompts and the data in "
            "them are sent there. Set it to `http://localhost:11434` in `.env` to keep them here.")
    try:
        port = (parsed.port if local else None) or DEFAULT_PORT
    except ValueError:  # a port that isn't a number
        port = DEFAULT_PORT
    open_on = []
    for address in own_addresses() if addresses is None else addresses:
        try:
            if probe(address, port):
                open_on.append(address)
        except ValueError:  # the network changed since the addresses were read
            continue
    if open_on:
        warnings.append(
            f"Ollama answers on {', '.join(f'`{a}:{port}`' for a in open_on)}, so other devices on your network "
            "can use it. It has no password. Remove `OLLAMA_HOST` (or set it to `127.0.0.1`) and restart Ollama.")
    return warnings
