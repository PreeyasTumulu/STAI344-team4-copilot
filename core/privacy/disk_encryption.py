"""Is this laptop's disk encrypted? (COP-112, DPDP s8(5))

Bicholia does not encrypt its own database. It relies on full-disk encryption, so a stolen laptop
does not give away clients' data. `status()` asks the operating system and Settings shows it:

- macOS: `fdesetup status` (FileVault)
- Windows: `manage-bde -status <system drive>` (BitLocker). It needs an administrator prompt; without
  one the answer is "unknown", not "off".
- anything else, or any error: "unknown"
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from typing import List, Optional

ON, OFF, UNKNOWN = "on", "off", "unknown"
TIMEOUT = 5  # seconds

HOW_TO = {
    "darwin": "Turn on FileVault: System Settings → Privacy & Security → FileVault.",
    "win32": "Turn on BitLocker or Device encryption: Settings → Privacy & security → Device encryption.",
}
NAMES = {"darwin": "FileVault", "win32": "BitLocker"}


def _run(command: List[str]) -> Optional[str]:
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
        return None
    return done.stdout if done.returncode == 0 else None


def status(platform: Optional[str] = None) -> str:
    """'on', 'off' or 'unknown'. Never raises."""
    platform = platform or sys.platform
    if platform == "darwin":
        out = _run(["fdesetup", "status"]) or ""
        # While encrypting, macOS says "FileVault is On" plus the progress; the first line decides.
        if re.search(r"FileVault is On", out):
            return ON
        return OFF if re.search(r"FileVault is Off", out) else UNKNOWN
    if platform == "win32":
        out = _run(["manage-bde", "-status", os.environ.get("SystemDrive", "C:")]) or ""
        # "Protection Off" also covers an encrypted drive with BitLocker suspended: the key is then
        # stored in the clear, so the data is not protected. Other display languages give "unknown".
        if re.search(r"Protection On\b", out):
            return ON
        return OFF if re.search(r"Protection Off\b", out) else UNKNOWN
    return UNKNOWN


def name(platform: Optional[str] = None) -> str:
    return NAMES.get(platform or sys.platform, "Disk encryption")


def how_to_enable(platform: Optional[str] = None) -> str:
    return HOW_TO.get(platform or sys.platform, "Turn on full-disk encryption in your system settings.")
