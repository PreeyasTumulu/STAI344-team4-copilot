# Privacy layer: the egress gate (COP-61)

`core/privacy/egress.py` is the only module allowed to make network calls. Design:
[R13 section 5](../../docs/research/R13-local-first-architecture.md#5-the-egress-gate-privacy-prompt).
`evals/test_egress.py` fails if any file in `core/`, `app/` or `scripts/` imports `requests`,
`httpx`, `urllib.request`, `aiohttp`, `socket` or google-auth's `requests` transport.

## Making a call

```python
from core.privacy import egress

resp = egress.request(
    "weather",                      # destination key: "ollama", "groq", "openrouter", "google", or your own
    "morning brief",                # purpose, shown in the prompt and the log
    "the city of the Mehta wedding",  # what is sent, in words (never the data itself)
    url="https://api.open-meteo.com/v1/forecast",
    method="GET",
    params={...},
    contains_user_data=False,       # public_web only: True means ask first
    event_id="evt_mehta",           # optional, goes into the log
)
```

Errors: catch `egress.exceptions.Timeout` / `egress.exceptions.ConnectionError` (re-exported from
requests) and `egress.EgressError`:

- `ConsentRequired`: the user has not allowed this destination. Nothing was sent.
  `exc.prompt()` is the dict the UI shows (same shape as the chat's privacy prompt).
- `EgressDenied`: strict local mode is on.

For an httpx client (the OpenAI SDK), pass `event_hooks=egress.httpx_event_hooks(dest, purpose)`.
`core/llm/agent_model.py` does this for the agent model.

## Classes

| Class | Destinations | Behaviour |
|---|---|---|
| `local` | Ollama on localhost or the home network | Allowed, not logged |
| `data_api` | `google` | Ask once (when connecting), then log every call |
| `external_ai` | `groq`, `openrouter`, Ollama on a remote host | Ask every time unless "Always for <provider>" |
| `public_web` | anything else | Allowed when `contains_user_data=False`; otherwise ask |

## Consent

- In chat, the graph asks before it uses a cloud model (consent node, LangGraph interrupt):
  **Allow once** (this run), **Always for <provider>**, or **Keep it local** (nothing sent).
- Outside the graph: `egress.record(dest, "always")`, `egress.get_gate().revoke(dest)`,
  `with egress.allow_once(dest): ...`, `egress.get_gate().set_mode("strict_local")` (COP-82).

## Files (git-ignored, in `data/`, or `BICHOLIA_DATA_DIR`)

- `privacy.json`: `{"version": 1, "mode": "ask" | "strict_local", "always": {"groq": "<when>"}}`
- `egress_log.jsonl`: one line per non-local call. Only the host is logged, never the path,
  query, body or keys:

```json
{"ts": "2026-12-02T18:40:11+05:30", "class": "external_ai", "dest": "api.groq.com", "destination": "groq",
 "purpose": "chat fallback", "event_id": null, "bytes_out": 1840, "decision": "allow_once",
 "trace_id": "9f2c…"}
```

`trace_id` is the chat run that made the call (COP-83), or `null` outside a chat (weather refresh,
Google sync). The Traces page uses it to link a call to its answer.

`decision` is `allow_once`, `always`, `allowed` (public web without user data), `deny` (the user
picked Keep it local), `blocked_ask` or `blocked_strict_local`. `get_gate().read_log()` returns the
lines (COP-72 links to it, COP-83 charts it).

## Redaction before cloud AI calls (COP-96)

`core/privacy/redact.py`. When the planner allows a cloud model, the model only sees placeholders:

| Kind | Example | Placeholder |
|---|---|---|
| Names of clients, vendor contacts, people in the register (full name and each part of 3+ letters) | Priya Mehta | `[PERSON_1]` |
| Phone numbers (Indian mobiles, `+country` numbers) | +91 98765 43210 | `[PHONE_1]` |
| Emails | priya.m@gmail.com | `[EMAIL_1]` |
| UPI IDs | priya@okaxis | `[UPI_1]` |
| IFSC codes | HDFC0001234 | `[IFSC_1]` |
| Bank account numbers (9–18 digits, or groups of four) | 123456789012 | `[ACCOUNT_1]` |

Other spellings count too (COP-111): phones split by dots, spaces or brackets, `name [at] mail [dot] com`,
lower-case IFSC codes, curly apostrophes, hyphens or extra spaces in names, and each person in a name like
"Nexus Ltd (Rajiv Sen)". Not recognised: nicknames, people who are not in the workspace, a name in another
script than the one saved, and numbers written as words.

- A full name is hidden in any case. A single first or last name is hidden only when capitalised, because
  many names are also everyday words ("may", "diya", "pooja"). So a first name typed in lower case, as in
  "call priya", does reach the cloud model. Each spelling comes back exactly as it was typed.
- The agent's cloud models are wrapped in `RedactingModel` (`core/llm/agent_model.py`). The graph keeps
  one `Redactor` per run, so a value gets the same placeholder in every step. The answer, the tool
  arguments and the stored messages get the real values back, locally.
- `OpenAICompatibleClient.generate` (`core/llm/cloud.py`) does the same for a single prompt.
- The privacy prompt carries `redacted_preview`: the question (and tool results) exactly as they will be
  sent. Chat shows it under "Exactly what will be sent".
- A request that names a person marked as a **minor** (full name) is never sent, not even redacted
  (`MinorDataBlocked`, DPDP s9). The local model can still answer.
- The mapping stays in memory for the run and is dropped when it ends. It is never logged.
- Names come from `redact.people()`: clients and vendor contacts today; the people register (COP-100)
  adds guests and the minor flag through `WorkspaceStore.list_people()`.
- While a cloud answer streams, the text has placeholders; the final answer has the real values.

## Still on their own HTTP path

The Google Calendar and Gmail connectors (`core/integrations/`) use google-auth's
`AuthorizedSession`. COP-71 moves them onto the gate as destination `google`. Until then they
are listed in `PENDING` in `evals/test_egress.py`.

## Retention and auto-delete (COP-97)

`core/privacy/retention.py`, run once when the app starts and from Settings → Privacy centre → Data retention.

- **Events:** erased N days after the event date (default 90; 30/90/180/365 or "never", which
  Settings warns against). Erasing removes the event's tasks, assignments, payments, notes, timeline,
  weather cache and document chunks, and the client if no other event uses them
  (`WorkspaceStore.erase_event`, `VectorStore.delete_event`). Vendors stay.
- **Files:** a document is deleted only if it is inside the data folder. PDFs are indexed in place,
  so originals anywhere else (the planner's folders, the repo) are never touched.
- **Traces:** question text and tool arguments older than N days are cleared; the numbers stay.
  An erased event's traces are cleared at once, whatever their age (`TraceStore.forget_event`).
- **Egress log:** lines older than one year are dropped, whatever N is (DPDP Rules: one year of logs).
  Lines of an erased event stay, without their event ID (IDs are made from titles).
- **Log:** each clean-up that removed something appends counts to `retention_log.jsonl`, never an
  event ID, title or name.
- **Proof (COP-110):** `evals/test_erasure.py` puts a made-up name in every store, erases the event and
  searches the raw bytes of every file in the data folder. Rows are deleted with SQLite's
  `secure_delete` on, because a plain `DELETE` leaves the text readable in the file. Rows deleted
  before this change are not overwritten until SQLite reuses their space. Still open: the Gmail and
  Calendar copies (COP-106) and erase/export of one person (COP-101).
- Files: `retention.json` (`{"days": 90}`), `retention_log.jsonl`, both in the data folder.

## Client privacy notice (COP-109)

`notice.py` builds the notice a planner shares with each client before collecting their details
(DPDP Act 2023 s5): what is collected, why, who receives it, how long it is kept, how to withdraw
consent or have data erased, and how to complain (grievance contact first, then the Data
Protection Board of India). It comes in English and Hindi, as copyable text and as a PDF
(Hindi uses the bundled Noto Sans Devanagari font, SIL OFL, see `fonts/OFL.txt`). Settings →
Client privacy notice shows it; the business name and grievance contact are asked for in
onboarding. Each wording gets a version ID (`notice_version`), recorded in
`data/privacy_notices.json` by `NoticeRegister`, so a consent record can name the notice given.
The Hindi wording should be checked by a native speaker before clients see it.

## Ollama exposure check (COP-92)

Ollama has no password. `ollama_exposure.check()` warns in Settings → Local models when
`OLLAMA_BASE_URL` is not this laptop, or when the Ollama port accepts connections on one of the
laptop's own network addresses (`OLLAMA_HOST=0.0.0.0`). The probe, `egress.own_port_open()`, opens
and closes a connection to the laptop itself and sends nothing.

## Disk encryption (COP-112)

Bicholia does not encrypt its own files: the workspace database, documents and logs are plain files
in the data folder. Our position for DPDP s8(5) is to rely on full-disk encryption (FileVault on
macOS, BitLocker on Windows) and to tell the planner when it is off. `disk_encryption.status()` asks
the operating system and returns `on`, `off` or `unknown`; Settings → Privacy centre → Disk encryption shows
it. On Windows the check needs administrator rights, so a normal start shows "could not check".
Encrypting the database itself is not done: the key would sit on the same disk.

## Privacy centre (COP-108)

Settings groups the planner-facing DPDP panels under one **Privacy centre** heading, in this order:
Data retention (COP-97), Client privacy notice (COP-109), Disk encryption (COP-112), and Records
(a link to the egress log on the Traces page, and the breach-response runbook from COP-98,
`docs/breach-response.md`, shown in an expander). The notice is built from the profile plus the live
retention setting (`retention.get_days()`), so it states the period the clean-up actually uses,
and changing the period records a new notice version. The consent register and the export and
erase buttons moved to Sprint 8 with COP-100 and COP-101.

## Children's data (COP-121)

`minors.py` holds the DPDP s9 rule for the people register (COP-100): a person marked as a minor is
saved only with a guardian (an adult in the register who has not withdrawn, or a typed name and a
phone or email) and the guardian's consent (how and when). `problems()` names what is missing; the
Privacy centre's **People and guardians** panel refuses to save until it returns nothing. Minors carry
a badge (`label()`, `badges()`) in the Privacy centre and on the Events page's People tab, and a
timeline item that names a minor by full or first name is badged too (`minors_named_in()`). Cloud
prompts are covered by the redaction in COP-96: `redact.people()` reads `is_minor` from the register,
and a minor's full name stops the call (`evals/test_minors.py` proves it on the seeded register).
