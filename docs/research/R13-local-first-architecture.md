# R13 – Local-first architecture for Bicholia

| | |
|---|---|
| **Ticket** | COP-53 |
| **Owner** | Preeyas |
| **Timebox** | 6 hours |
| **Date** | 22 Nov 2026 |
| **Status** | Presented, waiting for team sign-off on 23 Nov |

## 1. Question

How do we build the event-planner copilot so that:

1. the AI runs on the planner's own laptop (local models only by default),
2. it still works with Google Calendar and Gmail,
3. the planner can use it from a phone,
4. no user data reaches an external AI model without the planner knowing and agreeing, and
5. requests are always tied to the right event ("project")?

## 2. Rules (non-negotiable)

| # | Rule | How we check it |
|---|---|---|
| L1 | All models run locally through Ollama by default. Cloud models are off by default. | `config/models.yaml` `cloud.enabled: false`; test |
| L2 | All user data lives in `data/` on the laptop (SQLite, vector store, tokens, logs), git-ignored. | `.gitignore`; review |
| L3 | **Every** outbound network call goes through one module, the egress gate. | A test fails if `requests`/`httpx` is imported anywhere else |
| L4 | A call that sends user data to an **external AI model** always asks first, every time, unless the user chose "always for this provider". | Graph interrupt + test |
| L5 | A call to a **data API** the user connected (Google) asks once when connecting, then is logged. | Consent stored in `data/privacy.json` |
| L6 | Every outbound call is written to an audit log the user can read in Settings. | `data/egress_log.jsonl` |
| L7 | Text from emails, documents and web pages is untrusted. It can never trigger a tool on its own. | Red-team suite (COP-63) |
| L8 | "Strict local" mode blocks every outbound call except the local network. | Setting + test |

## 3. Local models

What we run today (R1, `config/models.yaml`): `qwen2.5:7b` for chat and tools, `llama3.2:3b` for
fast routing, `nomic-embed-text` for embeddings.

What changed since R1: the pivot adds 8+ workspace tools and structured extraction from vendor
emails, so tool-calling accuracy matters more than chat quality. Public evaluations (a Docker
evaluation of 21 local models over 3,570 tests, plus several blog benchmarks) point to **Qwen3
8B** as the best laptop-sized tool caller, at about 8 GB with Q4 quantisation, and report that
models under 7B are weak at tool calling. These are not audited benchmarks, so **COP-60
re-tests this on our own tools** before we change the default.

| Role | Today | Candidate | Used for |
|---|---|---|---|
| `chat` | qwen2.5:7b | qwen3:8b | Agent, tool calls, morning brief |
| `fast` | llama3.2:3b | keep | Intent routing, short classification (email intent), only where the eval shows it is good enough |
| `extract` (new) | – | same as `chat`, temperature 0 | Vendor email → Pydantic schema using Ollama structured outputs |
| `embed` | nomic-embed-text | keep | Documents |

**Structured outputs.** Ollama can constrain output to a JSON schema (constrained decoding).
That guarantees the *shape*, not that the values are right, so COP-56 reports field-level
accuracy on 20 real-looking emails, and we validate with Pydantic and retry once on failure.

**Making a small model good at planner work:**

- Resolve the event first. The agent state carries `active_event_id`. Tools take `event_id`.
  If it is missing and the user did not name an event, the agent asks a one-line question
  instead of guessing.
- Give the model short, typed tool results (IDs, names, amounts), not whole tables.
- Do arithmetic (totals, days left, budget used) in Python, never in the model.
- Keep prompts in `prompts/agent_v3.yaml` with a short planner glossary (COP-64).

## 4. Google Calendar and Gmail

### 4.1 Options

| Option | Calendar | Gmail | Setup | Notes |
|---|---|---|---|---|
| A. Google APIs, OAuth "Desktop app" client, loopback redirect | Read + write | Read (and send later) | One Google Cloud project for the team | Recommended. Tokens stored locally. |
| B. Private iCal (.ics) link | Read only | – | Paste a link | Fallback if OAuth is blocked; no writing |
| C. IMAP with an app password | – | Read | Needs 2-step verification | Fallback for Gmail; app passwords are less safe |
| D. Third-party sync service (Nylas etc.) | Read + write | Read + write | Account with them | Rejected: data goes through another company |

### 4.2 Scopes and Google's rules

- Calendar: `calendar.events` (read and write events) is a **sensitive** scope;
  `calendar.events.readonly` if we only read. We need write access to create holds.
- Gmail: `gmail.readonly` is a **restricted** scope. Public apps that use it need Google's
  verification, and a security assessment if the data is stored or sent to servers. We are a
  personal app with fewer than 100 users, which Google's guidance lets run unverified, with an
  "unverified app" warning on the consent screen.
- In **Testing** mode, refresh tokens expire after 7 days, so the user has to reconnect weekly.
  Google support replies say moving the app to **Production** avoids this, but community reports
  disagree for unverified apps. **COP-54 must test this.** If it fails, we accept weekly
  reconnects for the demo and document it.
- Ask for the narrowest scopes, and only when the user turns that feature on (Calendar and Gmail
  are separate switches).

### 4.3 How data flows

```
Google Calendar ──(egress gate: data API, logged)──► sync job ──► data/bicholia.db
Gmail (vendor addresses only) ──(egress gate)──► fetch ──► local model extracts ──► data/bicholia.db
                                                                                     │
                     UI widgets, chat, morning brief  ◄── read local store only ◄────┘
```

- We sync into the local store and the UI reads only the local store, so Bicholia works offline
  from the last sync.
- Email bodies and event titles are processed by the **local** model. They are never sent to a
  cloud model unless the user approves that specific call.
- Writing to Google (create a calendar hold) is an ACTION tool: Approve/Deny first.

## 5. The egress gate (privacy prompt)

One module, `core/privacy/egress.py`, is the only code allowed to make network calls (COP-61).

### 5.1 Destination classes

| Class | Examples | Default behaviour |
|---|---|---|
| `local` | Ollama on localhost, the phone on the home network | Allowed, not logged |
| `data_api` | Google Calendar, Gmail | Ask once when connecting; log every call |
| `external_ai` | Groq, OpenRouter, any cloud LLM | **Ask every time** (unless "always for this provider") |
| `public_web` | Weather, web search | Allowed without user data; ask if the query contains workspace data (client or vendor names) |

### 5.2 What the user sees

```
┌─ Your data is about to leave this laptop ───────────────────────┐
│ Bicholia wants to send this to Groq (external AI model):        │
│   • your question (212 characters)                              │
│   • 3 vendor names and 1 budget figure from "Mehta wedding"     │
│ Groq may store it under its own terms.                          │
│                                                                  │
│ [ Allow once ]  [ Always for Groq ]  [ Keep it local ]           │
└──────────────────────────────────────────────────────────────────┘
```

- Implemented with the same LangGraph `interrupt` as the ACTION confirmation, so it works in
  chat, the morning brief and background jobs.
- **Keep it local** retries with the local model or explains what cannot be done offline.
- The cloud fallback from COP-7 no longer switches silently: when the local model fails, it asks.
- A privacy chip is always visible in the UI: green **Local** or amber **External call**,
  linking to the audit log.

### 5.3 Audit log line

```json
{"ts":"2026-11-25T09:12:03+05:30","class":"external_ai","dest":"api.groq.com","purpose":"chat fallback",
 "event_id":"evt_mehta","bytes_out":1840,"decision":"allow_once"}
```

## 6. Data model ("projects" = events)

Every piece of data hangs off an **event**, so tool calls can always be scoped.

```mermaid
erDiagram
    CLIENT ||--o{ EVENT : books
    EVENT ||--o{ ASSIGNMENT : has
    VENDOR ||--o{ ASSIGNMENT : works_on
    ASSIGNMENT ||--o{ PAYMENT : schedules
    EVENT ||--o{ TASK : has
    EVENT ||--o{ TIMELINE_ITEM : runs
    EVENT ||--o{ DOCUMENT : stores
    EVENT ||--o{ NOTE : has
    EVENT ||--o{ CAL_ENTRY : links
    VENDOR ||--o{ EMAIL : sends
    EVENT ||--o{ EMAIL : about
```

| Table | Key fields |
|---|---|
| `client` | name, phone, email, notes |
| `event` | id, client_id, name, type, date_start, date_end, venue, guests, budget, currency, status (Inquiry, Booked, Planning, Final week, Done) |
| `vendor` | id, name, category, phone, email, rating, notes, custom fields (JSON per category) |
| `assignment` | event_id, vendor_id, role, quoted, contracted, status (Enquired → Quoted → Booked → Deposit paid → Paid in full / Cancelled) |
| `payment` | assignment_id, amount, due_date, paid_date, method |
| `task` | event_id, title, due, owner, done |
| `timeline_item` | event_id, time, title, vendor_id, call_time |
| `cal_entry` | google_id, event_id (nullable), start, end, title |
| `email` | gmail_id, vendor_id, event_id, intent, summary, needs_reply, amounts |
| `document` | path, event_id, vendor_id (links to the vector store chunks) |

Plain `sqlite3` + Pydantic models (COP-57); no ORM, matching the vector store from COP-41.

### 6.1 Event-scoped tool calling

| Tool | Risk | Example request |
|---|---|---|
| `list_events(status?)` | read | "What's on this month?" |
| `get_event(event_id)` | read | "Summarise the Mehta wedding" |
| `find_vendors(category, event_id?)` | read | "Which photographers have we used for weddings?" |
| `assign_vendor(event_id, vendor_id, role, quoted)` | action | "Book Rosa Florals for the Mehta wedding at ₹80,000" |
| `update_assignment_status(...)` | action | "Mark the caterer's deposit as paid" |
| `add_task(event_id, title, due)` | action | "Remind me to confirm the DJ sound check on 4 Dec" |
| `list_payments_due(days, event_id?)` | read | "What do I owe this week?" |
| `search_documents(query, event_id)` | read | "Cancellation clause in the caterer contract?" |
| `list_calendar(range, event_id?)` | read | "What's tomorrow?" |
| `create_calendar_hold(...)` | action + data_api | "Block Friday 3–5 pm for the venue walkthrough" |
| `inbox_needs_reply(event_id?)` | read | "Who's waiting on me?" |

## 7. Phone access

Decision from planning: **the laptop runs everything; the phone opens the Streamlit app in its browser.**

| Option | How | Pros | Cons | Verdict |
|---|---|---|---|---|
| A. Same Wi-Fi | Open `http://<laptop-ip>:port` | Zero setup | Only at home; plain HTTP | Supported |
| B. Tailscale + `tailscale serve` | Private network between phone and laptop, HTTPS URL | Works anywhere, nothing exposed to the internet | Install Tailscale on both devices | **Recommended** |
| C. Public tunnel (ngrok, Tailscale Funnel) | Public URL | Easy | Exposes the app to the internet. Ollama has no authentication | Rejected |
| D. On-device model (native app) | 1–3B model on the phone | Works without the laptop | Weak tool calling, a second app to build | Rejected for this term |

Rules: Ollama stays bound to localhost (never `0.0.0.0`); the web app asks for a passcode when
the request is not from localhost; the phone gets a "laptop offline" screen with the last-synced
read-only view when it cannot reach the laptop (stretch).

## 8. Frontend stack

**Constraint:** the course kickoff names Streamlit as the UI of the required stack, and the
mid-term paper requires the demo in the "Streamlit UI running locally". So the revamp stays in
Streamlit.

| Need | How in Streamlit |
|---|---|
| Themes | Upgrade from 1.32 to the current 1.x; `.streamlit/config.toml` light/dark theme, plus a small injected CSS file built from our tokens for accent presets |
| Widgets | `st.container(border=True)` cards in `st.columns`; show/hide and order from the local profile (a Settings list instead of drag-and-drop) |
| Navigation | `st.navigation` / `st.Page` with Today, Events, Vendors, Inbox, Chat, Settings; event switcher in the sidebar |
| Phone | Streamlit layouts stack on narrow screens; opened over home Wi-Fi or Tailscale. No installable PWA (Streamlit has no manifest), so a home-screen bookmark instead |
| Custom pieces | Only if a built-in widget cannot do it; no React rewrite |

COP-66 picks the mock-up direction and checks each one can be built this way.

## 9. Recommendation

Adopt rules L1–L8, the event-centred data model, the egress gate with the privacy prompt,
Google APIs via a Desktop OAuth client, and laptop-hosted phone access over Tailscale. Keep Streamlit as the UI. Re-test
the chat model on the new tools before switching to Qwen3.

## 10. Decision

_To be filled in at Sprint 5 planning (Mon 23 Nov 2026)._

## Sources

- [Docker – Local LLM tool calling: a practical evaluation](https://www.docker.com/blog/local-llm-tool-calling-a-practical-evaluation/)
- [LocalAIMaster – Best Ollama models for tool calling](https://localaimaster.com/blog/best-ollama-models-tool-calling)
- [Ollama docs – Structured outputs](https://docs.ollama.com/capabilities/structured-outputs)
- [Practical write-up on Ollama structured outputs with Pydantic](https://dev.to/jangwook_kim_e31e7291ad98/ollama-structured-outputs-in-practice-getting-type-safe-json-from-local-llms-with-pydantic-m38)
- [Google – Gmail API scopes](https://developers.google.com/workspace/gmail/api/auth/scopes)
- [Google – Calendar API scopes](https://developers.google.com/calendar/api/auth)
- [Google Cloud – OAuth verification FAQ](https://support.google.com/cloud/answer/13463817)
- [Google – Restricted scope verification](https://developers.google.com/identity/protocols/oauth2/production-readiness/restricted-scope-verification)
- [Google Ads API forum – Refresh token expires in 7 days](https://groups.google.com/g/adwords-api/c/Z_kihrf6VCE)
- [Open WebUI docs – Phone access with Tailscale](https://docs.openwebui.com/ecosystem/computer/phone-and-remote/tailscale)
- [Tailscale – Self-host a local AI stack](https://tailscale.com/blog/self-host-a-local-ai-stack/)
- [Remote Ollama access via Tailscale or WireGuard](https://glukhov.org/llm-hosting/ollama/ollama-remote-access/)
- [Streamlit 2026 release notes](https://docs.streamlit.io/develop/quick-reference/release-notes/2026)
