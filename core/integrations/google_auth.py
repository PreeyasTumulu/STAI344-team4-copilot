"""Where the Google OAuth tokens live (COP-106, DPDP s8(5) security safeguards).

Tokens go in the OS keyring (Windows Credential Manager, macOS Keychain). An old token file in
data/google/ is read once, moved into the keyring and deleted. If there is no keyring (a headless
Linux box), the file is used as before so nothing breaks.

Tests call `set_backend(fake)`; the fake only needs get_password, set_password and delete_password.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

SERVICE = "bicholia-google"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
_backend: Any = None


def set_backend(backend: Any) -> None:
    global _backend
    _backend = backend


def _keyring() -> Any:
    if _backend is not None:
        return _backend
    try:
        import keyring
        from keyring.backends import fail
        return None if isinstance(keyring.get_keyring(), fail.Keyring) else keyring
    except Exception:
        return None


def load(name: str, file: Path) -> Optional[str]:
    """The saved token JSON, or None. Moves a token file into the keyring the first time."""
    kr = _keyring()
    if kr is None:
        return file.read_text() if file.exists() else None
    token = kr.get_password(SERVICE, name)
    if token is None and file.exists():
        token = file.read_text()
        kr.set_password(SERVICE, name, token)
        file.unlink()
    return token


def save(name: str, file: Path, token: str) -> None:
    kr = _keyring()
    if kr is None:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(token)
        return
    kr.set_password(SERVICE, name, token)
    file.unlink(missing_ok=True)


def exists(name: str, file: Path) -> bool:
    kr = _keyring()
    return file.exists() or (kr is not None and kr.get_password(SERVICE, name) is not None)


def delete(name: str, file: Path) -> None:
    kr = _keyring()
    if kr is not None and kr.get_password(SERVICE, name) is not None:
        kr.delete_password(SERVICE, name)
    file.unlink(missing_ok=True)


def revoke(name: str, file: Path, post: Any = None) -> bool:
    """Ask Google to cancel the token, so it stops working even if a copy survives. True if it did.

    The call goes through the egress gate (logged as data_api). A failure must not stop the local
    delete, so the caller deletes either way.
    """
    import json
    from core.privacy import egress

    token = load(name, file)
    if not token:
        return False
    data = json.loads(token)
    secret = data.get("refresh_token") or data.get("token")
    try:
        if post is not None:
            return post(REVOKE_URL, params={"token": secret}, timeout=10).status_code == 200
        with egress.allow_once("google"):  # the planner just confirmed the disconnect
            resp = egress.request("google", "revoke the Google token", "the token only", url=REVOKE_URL,
                                  params={"token": secret}, timeout=10, contains_user_data=False)
        return resp.status_code == 200
    except Exception:
        return False
