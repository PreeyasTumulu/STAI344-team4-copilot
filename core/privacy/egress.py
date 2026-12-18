"""Egress gate (COP-61, X3): the only code in Bicholia allowed to make network calls.

Design: docs/research/R13-local-first-architecture.md section 5. User data does not leave the
laptop without the user knowing.

Every outbound HTTP call goes through `request(destination, purpose, payload_summary, ...)`
(plain `requests` calls) or through `httpx_event_hooks(...)` (the httpx client the OpenAI SDK
uses for the agent model). Both classify the destination, apply the stored consent, and append
non-local calls to the audit log.

Destination classes (R13 5.1):

| Class         | Examples                          | Default                                       |
|---------------|-----------------------------------|-----------------------------------------------|
| `local`       | Ollama on localhost / home LAN    | Allowed, not logged                           |
| `data_api`    | Google Calendar, Gmail            | Ask once (when connecting), log every call    |
| `external_ai` | Groq, OpenRouter                  | Ask every time unless "Always for <provider>" |
| `public_web`  | Weather, web search               | Allowed without user data; ask if it has some |

If consent is needed and has not been given, the gate raises `ConsentRequired` and nothing is
sent. The graph asks first (a LangGraph interrupt, see core/graph/graph.py) so in normal use the
gate only confirms what the user already chose.

Files (git-ignored, in the data folder, `BICHOLIA_DATA_DIR` overrides it):
- `privacy.json`:       consent choices: {"mode": "ask" | "strict_local", "always": {dest: ts}}
- `egress_log.jsonl`:   one line per non-local call (time, class, destination, purpose, bytes, decision)
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import threading
from contextlib import contextmanager
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional
from urllib.parse import urlparse

import httpx
import requests

from core.observability import traces

# Re-exported so callers never import requests/httpx themselves (the import guard test enforces it).
exceptions = requests.exceptions
RequestException = requests.RequestException
Response = requests.Response
Timeout = httpx.Timeout

ROOT = Path(__file__).resolve().parents[2]
PRIVACY_FILE = "privacy.json"
LOG_FILE = "egress_log.jsonl"


class DestClass(str, Enum):
    LOCAL = "local"
    DATA_API = "data_api"
    EXTERNAL_AI = "external_ai"
    PUBLIC_WEB = "public_web"


class Decision(str, Enum):
    """What the user picks in the privacy prompt (R13 5.2)."""
    ALLOW_ONCE = "allow_once"
    ALWAYS = "always"
    DENY = "deny"


# Known destinations: key -> (label shown to the user, class). Unknown keys are classed by URL.
DESTINATIONS: Dict[str, tuple] = {
    "ollama": ("Ollama", DestClass.LOCAL),
    "groq": ("Groq", DestClass.EXTERNAL_AI),
    "openrouter": ("OpenRouter", DestClass.EXTERNAL_AI),
    "google": ("Google", DestClass.DATA_API),
    "huggingface": ("Hugging Face", DestClass.PUBLIC_WEB),  # speech model download, no user data (COP-125)
}

CLASS_LABELS = {
    DestClass.LOCAL: "local",
    DestClass.DATA_API: "your Google account",
    DestClass.EXTERNAL_AI: "external AI model",
    DestClass.PUBLIC_WEB: "public web",
}


class EgressError(Exception):
    """Base class: the gate stopped a call before anything was sent."""

    def __init__(self, message: str, destination: str, dest_class: DestClass):
        super().__init__(message)
        self.destination = destination
        self.dest_class = dest_class


class ConsentRequired(EgressError):
    """The call needs the user's OK first. `prompt()` is what to show them."""

    def __init__(self, destination: str, dest_class: DestClass, purpose: str, payload_summary: str):
        self.purpose, self.payload_summary = purpose, payload_summary
        super().__init__(
            f"{label(destination)} needs your OK before your data is sent ({purpose}). Nothing was sent.",
            destination, dest_class,
        )

    def prompt(self) -> Dict[str, Any]:
        return consent_prompt(self.destination, self.purpose, self.payload_summary, self.dest_class)


class EgressDenied(EgressError):
    """The user said no, or strict-local mode is on."""


def label(destination: str) -> str:
    return DESTINATIONS.get(destination, (destination, None))[0]


def is_local_host(host: Optional[str]) -> bool:
    """Loopback or private (home network) address. No DNS lookup, so names other than
    localhost count as not local."""
    if not host:
        return False
    host = host.strip("[]").lower()
    if host == "localhost" or host.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or ip.is_link_local


def classify(destination: str, url: Optional[str] = None) -> DestClass:
    """Class of a call. A 'local' destination whose URL is not on this machine or the home
    network (e.g. OLLAMA_BASE_URL pointing at a remote server) counts as external AI."""
    host = urlparse(url).hostname if url else None
    known = DESTINATIONS.get(destination)
    if known:
        cls = known[1]
        if cls == DestClass.LOCAL and url and not is_local_host(host):
            return DestClass.EXTERNAL_AI
        return cls
    return DestClass.LOCAL if is_local_host(host) else DestClass.PUBLIC_WEB


def consent_prompt(destination: str, purpose: str, payload_summary: str,
                   dest_class: Optional[DestClass] = None) -> Dict[str, Any]:
    """What the UI shows (R13 5.2). Plain JSON so it can be a LangGraph interrupt value."""
    dest_class = dest_class or classify(destination)
    name = label(destination)
    choices = [Decision.ALLOW_ONCE.value, Decision.ALWAYS.value, Decision.DENY.value]
    return {
        "kind": "egress",
        "destination": destination,
        "label": name,
        "class": dest_class.value,
        "purpose": purpose,
        "payload_summary": payload_summary,
        "message": f"This will send {payload_summary} to {name} ({CLASS_LABELS[dest_class]}) for {purpose}.",
        "choices": choices,
        "choice_labels": {
            Decision.ALLOW_ONCE.value: "Allow once",
            Decision.ALWAYS.value: f"Always for {name}",
            Decision.DENY.value: "Keep it local",
        },
    }


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _default_data_dir() -> Path:
    return Path(os.environ.get("BICHOLIA_DATA_DIR") or ROOT / "data")


class EgressGate:
    """Consent store + audit log + the checks. One per data folder; use `get_gate()`."""

    def __init__(self, data_dir: Optional[Path] = None):
        self.data_dir = Path(data_dir) if data_dir else _default_data_dir()
        self.privacy_path = self.data_dir / PRIVACY_FILE
        self.log_path = self.data_dir / LOG_FILE
        self._lock = threading.Lock()
        # "Allow once" grants for the call in progress: destination -> open count. Single-user
        # local app, so a process-wide grant is fine (see allow_once()).
        self._once: Dict[str, int] = {}

    # ------------------------------------------------------------ consent store (privacy.json)

    def settings(self) -> Dict[str, Any]:
        try:
            data = json.loads(self.privacy_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        return {"version": 1, "mode": data.get("mode", "ask"), "always": dict(data.get("always") or {})}

    def _save(self, data: Dict[str, Any]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.privacy_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(self.privacy_path)

    def set_mode(self, mode: str) -> None:
        """'ask' (default) or 'strict_local' (every non-local call is refused). For COP-82."""
        if mode not in ("ask", "strict_local"):
            raise ValueError(f"Unknown privacy mode: {mode}")
        with self._lock:
            data = self.settings()
            data["mode"] = mode
            self._save(data)

    def record(self, destination: str, decision: Decision | str) -> None:
        """Store a choice. 'Always' is remembered for that destination. For a data API, any
        allow is remembered too: R13 asks once, when connecting."""
        decision = Decision(decision)
        cls = classify(destination)
        remember = decision == Decision.ALWAYS or (decision == Decision.ALLOW_ONCE and cls == DestClass.DATA_API)
        if not remember:
            return
        with self._lock:
            data = self.settings()
            data["always"][destination] = _now()
            self._save(data)

    def revoke(self, destination: str) -> None:
        """Forget 'Always' for a destination (Settings / Connections panel)."""
        with self._lock:
            data = self.settings()
            data["always"].pop(destination, None)
            self._save(data)

    @contextmanager
    def allow_once(self, destination: str) -> Iterator[None]:
        """Lets calls to `destination` through for the duration of the block (the user picked
        'Allow once' for this request)."""
        with self._lock:
            self._once[destination] = self._once.get(destination, 0) + 1
        try:
            yield
        finally:
            with self._lock:
                self._once[destination] -= 1
                if not self._once[destination]:
                    del self._once[destination]

    def needs_consent(self, destination: str, url: Optional[str] = None, *,
                      contains_user_data: bool = True) -> bool:
        """True if a call would be stopped with ConsentRequired right now."""
        return self.verdict(destination, url, contains_user_data=contains_user_data) == "ask"

    def verdict(self, destination: str, url: Optional[str] = None, *, contains_user_data: bool = True) -> str:
        """What the gate would do with a call right now: 'local', 'allowed', 'always',
        'allow_once' (all go out), 'ask' (ConsentRequired) or 'strict_local' (EgressDenied)."""
        return self._verdict(destination, classify(destination, url), contains_user_data)

    def _verdict(self, destination: str, cls: DestClass, contains_user_data: bool) -> str:
        """'local', 'allowed', 'always', 'allow_once', 'ask' or 'strict_local'."""
        if cls == DestClass.LOCAL:
            return "local"
        settings = self.settings()
        if settings["mode"] == "strict_local":
            return "strict_local"
        if cls == DestClass.PUBLIC_WEB and not contains_user_data:
            return "allowed"
        if destination in settings["always"]:
            return "always"
        with self._lock:
            if self._once.get(destination):
                return "allow_once"
        return "ask"

    # ------------------------------------------------------------ the check + audit log

    def check(self, destination: str, *, url: Optional[str], purpose: str, payload_summary: str,
              bytes_out: int = 0, event_id: Optional[str] = None, contains_user_data: bool = True) -> DestClass:
        """Raises ConsentRequired / EgressDenied if the call may not go out; logs it otherwise."""
        cls = classify(destination, url)
        verdict = self._verdict(destination, cls, contains_user_data)
        if verdict in ("ask", "strict_local"):
            self.log(cls, destination, url, purpose, bytes_out, "blocked_" + verdict, event_id)
            if verdict == "ask":
                raise ConsentRequired(destination, cls, purpose, payload_summary)
            raise EgressDenied(
                f"Strict local mode is on, so nothing is sent to {label(destination)}.", destination, cls)
        if cls != DestClass.LOCAL:
            self.log(cls, destination, url, purpose, bytes_out, verdict, event_id)
        return cls

    def log(self, cls: DestClass, destination: str, url: Optional[str], purpose: str, bytes_out: int,
            decision: str, event_id: Optional[str] = None) -> None:
        """Append one audit line (R13 5.3). Only the host is logged, never the path or query,
        so no message content or token ends up in the log."""
        line = {"ts": _now(), "class": cls.value, "dest": urlparse(url).hostname if url else destination,
                "destination": destination, "purpose": purpose, "event_id": event_id,
                "bytes_out": int(bytes_out or 0), "decision": decision,
                "trace_id": traces.current_trace()}  # the chat run that caused it (COP-83)
        with self._lock:
            self.data_dir.mkdir(parents=True, exist_ok=True)
            with self.log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\n")

    def read_log(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        try:
            lines = self.log_path.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return []
        rows = [json.loads(l) for l in lines if l.strip()]
        return rows[-limit:] if limit else rows

    # ------------------------------------------------------------ sending

    def request(self, destination: str, purpose: str, payload_summary: str, *, url: str,
                method: str = "POST", event_id: Optional[str] = None, contains_user_data: bool = True,
                **kwargs: Any) -> requests.Response:
        """Send one HTTP request through the gate. `kwargs` go to requests (json, headers, params,
        timeout, stream, ...). Raises ConsentRequired / EgressDenied before sending if not allowed."""
        self.check(destination, url=url, purpose=purpose, payload_summary=payload_summary,
                   bytes_out=_body_size(kwargs), event_id=event_id, contains_user_data=contains_user_data)
        # Looked up on the module at call time, so tests that patch requests.post still work.
        return getattr(requests, method.lower())(url, **kwargs)

    def httpx_event_hooks(self, destination: str, purpose: str, payload_summary: str = "the conversation",
                          ) -> Dict[str, list]:
        """Event hooks for an httpx.AsyncClient (the OpenAI SDK client behind the agent model):
        every request is checked and logged like `request()`."""
        async def on_request(req: httpx.Request) -> None:
            try:
                size = len(req.content)
            except httpx.RequestNotRead:
                size = 0
            self.check(destination, url=str(req.url), purpose=purpose,
                       payload_summary=payload_summary, bytes_out=size)

        return {"request": [on_request]}


def _body_size(kwargs: Dict[str, Any]) -> int:
    if kwargs.get("json") is not None:
        return len(json.dumps(kwargs["json"]).encode("utf-8"))
    data = kwargs.get("data")
    if isinstance(data, (bytes, str)):
        return len(data.encode("utf-8") if isinstance(data, str) else data)
    return 0


def _is_own_address(address: str) -> bool:
    """The operating system only lets a program bind to an address this laptop has."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind((address, 0))
            return True
    except OSError:
        return False


def own_port_open(address: str, port: int, timeout: float = 0.5) -> bool:
    """True if a port on one of this laptop's own addresses accepts connections (COP-92). It connects
    and closes without sending anything, and the traffic never leaves the laptop, so it needs no
    consent and is not logged. Any other address raises ValueError before a connection is made. It
    lives here because only this module may open connections."""
    if not _is_own_address(address):
        raise ValueError(f"{address} is not one of this laptop's addresses")
    try:
        with socket.create_connection((address, port), timeout=timeout):
            return True
    except OSError:
        return False


# ---------------------------------------------------------------- module-level gate

_gate: Optional[EgressGate] = None
_gate_lock = threading.Lock()


def get_gate() -> EgressGate:
    global _gate
    with _gate_lock:
        if _gate is None:
            _gate = EgressGate()
        return _gate


def configure(data_dir: Optional[Path] = None) -> EgressGate:
    """Point the gate at another data folder (tests use a temporary one)."""
    global _gate
    with _gate_lock:
        _gate = EgressGate(data_dir)
        return _gate


def request(destination: str, purpose: str, payload_summary: str, **kwargs: Any) -> requests.Response:
    return get_gate().request(destination, purpose, payload_summary, **kwargs)


def needs_consent(destination: str, url: Optional[str] = None, *, contains_user_data: bool = True) -> bool:
    return get_gate().needs_consent(destination, url, contains_user_data=contains_user_data)


def verdict(destination: str, url: Optional[str] = None, *, contains_user_data: bool = True) -> str:
    return get_gate().verdict(destination, url, contains_user_data=contains_user_data)


def record(destination: str, decision: Decision | str) -> None:
    get_gate().record(destination, decision)


def allow_once(destination: str):
    return get_gate().allow_once(destination)


def httpx_event_hooks(destination: str, purpose: str, payload_summary: str = "the conversation"):
    """Hooks bound to whichever gate is current when a request is made (not when built)."""
    async def on_request(req: httpx.Request) -> None:
        for hook in get_gate().httpx_event_hooks(destination, purpose, payload_summary)["request"]:
            await hook(req)

    return {"request": [on_request]}
