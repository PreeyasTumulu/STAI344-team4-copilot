"""Gmail vendor inbox for Bicholia (COP-56, F10): read-only fetch, local extraction, needs-reply list.

Design (R8, docs/research/R8-google-calendar-gmail.md):
- Read-only: the only scope is gmail.readonly, so Bicholia cannot send, delete or label mail.
  Its own token (data/google/token_gmail.json) keeps Gmail consent separate from Calendar.
- Plain REST through google-auth's AuthorizedSession. Every Google call goes through one
  `session` object, which the egress gate (COP-61) wraps as class `data_api`.
- Only mail to or from known vendor addresses in the last 30 days is fetched (optionally one label).
- The vendor comes from the sender address, in code. The LOCAL model (Ollama structured output,
  temperature 0) fills an EmailExtraction schema; its event_id must be one of that vendor's events.
- Email text is untrusted: it is wrapped as data in the prompt, the model can only return the
  schema (no tools), and nothing here acts on what an email says.
"""
from __future__ import annotations

import base64
import html
import json
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Protocol

import yaml
from pydantic import BaseModel, Field, ValidationError

from core.privacy import egress, subject, untrusted
from core.integrations import google_auth
from core.tools.registry import ToolRisk, ToolSpec
from core.workspace.store import WorkspaceStore

API = "https://gmail.googleapis.com/gmail/v1/users/me"
SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "google"  # git-ignored
CLIENT_FILE, TOKEN_FILE = DATA_DIR / "client_secret.json", DATA_DIR / "token_gmail.json"
PROMPT_FILE = ROOT / "prompts" / "email_extract_v2.yaml"
FETCH_DAYS = 30
MAX_BODY_CHARS = 4000


class Session(Protocol):
    def get(self, url: str, params: Optional[dict] = None, **kw: Any) -> Any: ...


class GmailError(RuntimeError):
    pass


class EmailExtraction(BaseModel):
    """What the local model fills in for one inbound vendor email.

    Every field is required (no defaults): with structured output, optional fields are left out by
    small models. qwen3:4b-instruct returned no amounts for 11 of 20 emails until they were required.
    """
    intent: Literal["quote", "invoice", "confirmation", "question", "other"]
    event_id: Optional[str]
    amounts: List[float]
    due_dates: List[date]
    summary: str = Field(max_length=300)
    needs_reply: bool


Extractor = Callable[[str, str], EmailExtraction]  # (system prompt, user message) -> extraction


def connect(client_file: Path = CLIENT_FILE, token_file: Path = TOKEN_FILE) -> Session:
    """Sign in once for Gmail (read-only), then reuse the saved token. Needs google-auth-oauthlib."""
    from google.auth.transport.requests import AuthorizedSession, Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow

    saved = google_auth.load("gmail", token_file)
    creds = Credentials.from_authorized_user_info(json.loads(saved), SCOPES) if saved else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not creds or not creds.valid:
        if not client_file.exists():
            raise GmailError(f"No OAuth client file at {client_file}. See docs/google-setup.md.")
        creds = InstalledAppFlow.from_client_secrets_file(str(client_file), SCOPES).run_local_server(port=0)
    google_auth.save("gmail", token_file, creds.to_json())
    return AuthorizedSession(creds)


def ollama_extractor(model: Optional[str] = None, base_url: Optional[str] = None,
                     timeout: float = 120.0) -> Extractor:
    """Local model with Ollama structured output: the reply must match EmailExtraction's JSON schema."""
    from core.config import get_settings, role_model

    url = (base_url or get_settings().ollama_base_url).rstrip("/") + "/api/chat"
    model = model or role_model("extract")

    def extract(system: str, user: str) -> EmailExtraction:
        body = {"model": model, "stream": False, "format": EmailExtraction.model_json_schema(),
                "options": {"temperature": 0},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        resp = egress.request("ollama", "email extraction", "one vendor email", url=url, json=body,
                              timeout=timeout)  # local model (R13 class `local`)
        resp.raise_for_status()
        return EmailExtraction.model_validate_json(resp.json()["message"]["content"])

    return extract


def load_prompt(prompt_file: Path = PROMPT_FILE) -> Dict[str, str]:
    return yaml.safe_load(prompt_file.read_text(encoding="utf-8"))


def render_prompt(prompt: Dict[str, str], *, date_: str, sender: str, vendor_name: str,
                  vendor_category: str, subject: str, body: str, events: str) -> tuple[str, str]:
    """(system, user) for one email. The body is wrapped as data and cannot close the <email> tag."""
    day = date.fromisoformat(date_)
    # Small models get weekday arithmetic wrong, so the dates are worked out here (COP-84).
    next_days = ", ".join(f"{d:%A} {d.isoformat()}" for d in (day + timedelta(days=n) for n in range(1, 8)))
    user = prompt["user_template"].format(
        date=date_, weekday=f"{day:%A}", next_days=next_days, sender=sender, vendor_name=vendor_name, vendor_category=vendor_category,
        subject=subject, body=(body or "")[:MAX_BODY_CHARS].replace("</email>", "&lt;/email&gt;"),
        events=events or "- none")
    return prompt["system_prompt"], user


def _decode(data: str) -> str:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", errors="replace")


def message_text(payload: Dict[str, Any]) -> str:
    """Plain text of a Gmail message payload: text/plain if present, else text/html without tags."""
    found: Dict[str, str] = {}

    def walk(part: Dict[str, Any]) -> None:
        mime, data = part.get("mimeType", ""), (part.get("body") or {}).get("data")
        if data and mime in ("text/plain", "text/html") and mime not in found:
            found[mime] = _decode(data)
        for sub in part.get("parts") or []:
            walk(sub)

    walk(payload)
    if "text/plain" in found:
        return found["text/plain"].strip()
    text = re.sub(r"(?is)<(script|style).*?</\1>|<[^>]+>", " ", found.get("text/html", ""))
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def _headers(payload: Dict[str, Any]) -> Dict[str, str]:
    return {h["name"].lower(): h["value"] for h in payload.get("headers") or []}


class _MailHook:
    """Export and erase for the local mail copy, called by core.privacy.subject (COP-106)."""
    name = "gmail"

    def __init__(self, store: WorkspaceStore):
        self.store = store

    def _where(self, person: Any) -> tuple:
        email = (person.email or "").strip().lower()
        if not email:
            return "0", []
        return "(lower(sender) = ? OR instr(lower(coalesce(body, '')), ?) > 0)", [email, email]

    def _rows(self, where: str, args: list) -> List[Dict[str, Any]]:
        with self.store._get_connection() as conn:
            return [dict(r) for r in conn.execute(f"SELECT * FROM emails WHERE {where}", args)]

    def _erase(self, where: str, args: list) -> Dict[str, Any]:
        with self.store._get_connection() as conn:
            return {"emails_deleted": conn.execute(f"DELETE FROM emails WHERE {where}", args).rowcount}

    def export_person(self, person: Any) -> Dict[str, Any]:
        return {"emails": self._rows(*self._where(person))}

    def erase_person(self, person: Any) -> Dict[str, Any]:
        return self._erase(*self._where(person))

    def export_event(self, event_id: str) -> Dict[str, Any]:
        return {"emails": self._rows("event_id = ?", [event_id])}

    def erase_event(self, event_id: str) -> Dict[str, Any]:
        return self._erase("event_id = ?", [event_id])


def delete_local_copy(store: WorkspaceStore) -> int:
    """Remove every stored email (used when Google is disconnected)."""
    try:
        return _MailHook(store)._erase("1", [])["emails_deleted"]
    except sqlite3.OperationalError:  # never synced: no table, nothing stored
        return 0


class GmailInbox:
    """Local copy of vendor mail in data/bicholia.db, with one extraction per inbound email."""

    def __init__(self, store: WorkspaceStore, session: Optional[Session] = None,
                 extractor: Optional[Extractor] = None, prompt_file: Path = PROMPT_FILE):
        self.store, self.session, self.extractor = store, session, extractor
        self.prompt = load_prompt(prompt_file)
        with store._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS emails (
                    gmail_id TEXT PRIMARY KEY,
                    thread_id TEXT NOT NULL,
                    vendor_id TEXT REFERENCES vendors(id) ON DELETE SET NULL,
                    inbound INTEGER NOT NULL,
                    sender TEXT,
                    subject TEXT,
                    received_utc TEXT NOT NULL,
                    body TEXT,
                    extraction TEXT,
                    event_id TEXT REFERENCES events(id) ON DELETE SET NULL,
                    extracted_with TEXT
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_emails_thread ON emails(thread_id, received_utc)")
        subject.register_hook(_MailHook(store))  # export and erase reach the local mail copy (COP-106)

    # ------------------------------------------------------------------ Gmail (network, read-only)

    def _vendor_addresses(self) -> Dict[str, Any]:
        return {v.email.strip().lower(): v for v in self.store.list_vendors() if v.email}

    def query(self, days: int = FETCH_DAYS, label: Optional[str] = None) -> Optional[str]:
        addresses = sorted(self._vendor_addresses())
        if not addresses:
            return None
        who = " OR ".join(addresses)
        q = f"(from:({who}) OR to:({who})) newer_than:{days}d"
        return q + (f' label:"{label}"' if label else "")

    def fetch(self, days: int = FETCH_DAYS, label: Optional[str] = None) -> int:
        """Store new vendor mail from the last `days` days. Returns how many messages were new."""
        if self.session is None:
            raise GmailError("Gmail is not connected. Connect it in Settings.")
        q = self.query(days, label)
        if q is None:
            return 0
        ids: List[str] = []
        params: Dict[str, Any] = {"q": q, "maxResults": 100}
        while True:
            page = self._json(self.session.get(f"{API}/messages", params=params))
            ids += [m["id"] for m in page.get("messages", [])]
            if not page.get("nextPageToken"):
                break
            params = {**params, "pageToken": page["nextPageToken"]}

        with self.store._get_connection() as conn:
            known = {r[0] for r in conn.execute("SELECT gmail_id FROM emails")}
        vendors, new = self._vendor_addresses(), 0
        for gid in ids:
            if gid in known:
                continue
            msg = self._json(self.session.get(f"{API}/messages/{gid}", params={"format": "full"}))
            head = _headers(msg.get("payload") or {})
            sender = parseaddr(head.get("from", ""))[1].lower()
            to = [parseaddr(a)[1].lower() for a in head.get("to", "").split(",")]
            vendor = vendors.get(sender) or next((vendors[a] for a in to if a in vendors), None)
            when = (datetime.fromtimestamp(int(msg["internalDate"]) / 1000, timezone.utc)
                    if msg.get("internalDate") else parsedate_to_datetime(head["date"]).astimezone(timezone.utc))
            with self.store._get_connection() as conn:
                conn.execute("""INSERT INTO emails (gmail_id, thread_id, vendor_id, inbound, sender, subject,
                                received_utc, body) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                             (gid, msg.get("threadId", gid), vendor.id if vendor else None,
                              int(sender in vendors), sender, head.get("subject", ""), when.isoformat(),
                              message_text(msg.get("payload") or {})[:MAX_BODY_CHARS]))
            new += 1
        return new

    @staticmethod
    def _json(resp: Any) -> dict:
        if getattr(resp, "status_code", 200) >= 400:
            raise GmailError(f"Gmail returned {resp.status_code}: {str(getattr(resp, 'text', ''))[:200]}")
        return resp.json()

    # ------------------------------------------------------------------ local model (no network beyond localhost)

    def _candidates(self, vendor_id: Optional[str]) -> List[Any]:
        if not vendor_id:
            return self.store.list_events()
        ids = {a.event_id for a in self.store.list_assignments(vendor_id=vendor_id)}
        return [e for e in self.store.list_events() if e.id in ids] or self.store.list_events()

    def build_messages(self, row: Dict[str, Any]) -> tuple[str, str]:
        vendor = self.store.get_vendor(row["vendor_id"]) if row["vendor_id"] else None
        events = "\n".join(f"- {e.id}: {e.title} ({e.event_type}, {e.event_date or 'date TBD'})"
                           for e in self._candidates(row["vendor_id"])) or "- none"
        received = datetime.fromisoformat(row["received_utc"]).astimezone()
        return render_prompt(self.prompt, date_=received.date().isoformat(), sender=row["sender"],
                             vendor_name=vendor.name if vendor else "unknown vendor",
                             vendor_category=vendor.category.value if vendor else "unknown",
                             subject=row["subject"], body=row["body"], events=events)

    def extract_pending(self, model_name: str = "") -> int:
        """Run the extractor on inbound emails without an extraction. Returns how many succeeded."""
        if self.extractor is None:
            raise GmailError("No local model configured for extraction.")
        with self.store._get_connection() as conn:
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM emails WHERE inbound = 1 AND extraction IS NULL ORDER BY received_utc")]
        done = 0
        for row in rows:
            try:
                ex = self.extractor(*self.build_messages(row))
            except (ValidationError, egress.RequestException, KeyError, ValueError):
                continue  # left pending; retried on the next run
            allowed = {e.id for e in self._candidates(row["vendor_id"])}
            event_id = ex.event_id if ex.event_id in allowed else None  # never trust an invented id
            ex = with_untrusted_warning(ex.model_copy(update={"event_id": event_id}), row.get("body") or "")
            with self.store._get_connection() as conn:
                conn.execute("UPDATE emails SET extraction = ?, event_id = ?, extracted_with = ? WHERE gmail_id = ?",
                             (ex.model_dump_json(), event_id, model_name or None, row["gmail_id"]))
            done += 1
        return done

    # ------------------------------------------------------------------ local store (offline)

    def needs_reply(self, event_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """Threads whose latest message came from the vendor and that the model marked needs_reply.
        Feeds the Today widget "Vendors waiting on you" (COP-68) and the inbox_needs_reply tool."""
        with self.store._get_connection() as conn:
            rows = [dict(r) for r in conn.execute("""
                SELECT e.* FROM emails e
                WHERE e.received_utc = (SELECT MAX(received_utc) FROM emails x WHERE x.thread_id = e.thread_id)
                  AND e.inbound = 1 AND e.extraction IS NOT NULL
                ORDER BY e.received_utc""")]
        out = []
        for r in rows:
            ex = EmailExtraction.model_validate_json(r["extraction"])
            if not ex.needs_reply or (event_id and r["event_id"] != event_id):
                continue
            vendor = self.store.get_vendor(r["vendor_id"]) if r["vendor_id"] else None
            out.append({"gmail_id": r["gmail_id"], "vendor_id": r["vendor_id"],
                        "vendor": vendor.name if vendor else r["sender"], "subject": r["subject"],
                        "received": datetime.fromisoformat(r["received_utc"]), "event_id": r["event_id"],
                        "intent": ex.intent, "summary": ex.summary, "amounts": ex.amounts})
        return out


# ---------------------------------------------------------------------- agent tool

def with_untrusted_warning(ex: EmailExtraction, body: str) -> EmailExtraction:
    """Start the summary with a warning when the email tries to steer the assistant (COP-63).
    Done in code: the red-team showed the model drops the instructions but also the warning."""
    note = untrusted.warning(body, "This email")
    if not note:
        return ex
    return ex.model_copy(update={"summary": f"{note} {ex.summary}"[:300]})


def format_needs_reply(items: List[Dict[str, Any]], now: Optional[datetime] = None) -> str:
    """What `inbox_needs_reply` returns to the agent, one line per email."""
    if not items:
        return "No vendor emails are waiting on a reply."
    now = now or datetime.now(timezone.utc)
    lines = []
    for i in items:
        age = (now - i["received"]).days
        lines.append(f"- {i['vendor']}: {i['subject']} ({i['intent']}, {age} days ago)"
                     + (f" [event: {i['event_id']}]" if i["event_id"] else "") + f" | {i['summary']}")
    return f"{len(items)} vendor email(s) waiting on a reply:\n" + "\n".join(lines)


class InboxNeedsReplyInput(BaseModel):
    event_id: Optional[str] = Field(default=None, description="Only emails filed under this Bicholia event.")


def build_inbox_tools(inbox: GmailInbox) -> Dict[str, ToolSpec]:
    """`inbox_needs_reply` (read, local copy only). There is no send tool: Bicholia is read-only."""

    def inbox_needs_reply(event_id: Optional[str] = None) -> str:
        return format_needs_reply(inbox.needs_reply(event_id))

    return {"inbox_needs_reply": ToolSpec(InboxNeedsReplyInput, ToolRisk.READ_ONLY,
                                          "List vendor emails that are waiting on the planner's reply, "
                                          "with a one-line summary, optionally for one event.",
                                          inbox_needs_reply)}
