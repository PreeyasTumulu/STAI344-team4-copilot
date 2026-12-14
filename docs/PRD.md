# Bicholia – Product Requirements Document (PRD)

| | |
|---|---|
| **Course** | STAI344 Software & AI Project Management |
| **Team** | Team 4444 – Preeyas Tumulu (Scrum Master), Gayatri Tyagi, Megh Vyas, Anton Raj |
| **Jira** | Space "AI Copilot (Team 4444)", key `COP` |
| **Repo** | https://github.com/PreeyasTumulu/STAI344-team4-copilot |
| **Status** | v0.3 – DPDP compliance added (COP-95, 12 Dec 2026); v0.2 Bicholia pivot adopted at Sprint 5 planning (23 Nov 2026) |
| **Owner** | Scrum Master (changes only via a ticketed PR) |
| **Last updated** | 12 Dec 2026 |

> **What changed in v0.2.** At the mid-term demo the faculty said the copilot had no specific
> target user. We now build for **one user: the solo or small-team event planner**, and the
> product is renamed **Bicholia**. Sections 2, 3, 6, 7, 11, 12 and 13 are rewritten; the process
> sections (1, 8, 9) are unchanged. Research behind the change:
> [R12 persona](research/R12-event-planner-persona.md) and
> [R13 local-first architecture](research/R13-local-first-architecture.md).

> Items marked **[DECIDE]** are open and must be settled in a team meeting. Items marked **[RESEARCH]** are decided by a research spike (see section 9).

---

## 1. Why we are building this

This project is graded on **how we build**, not only on what we build. The instructor checks the Jira board and GitHub every week for:

- scoped, timeboxed tickets that move (no "Ghost Town" board, nothing stuck in In Progress for 7 days),
- a concluding comment on every closed ticket, including failed experiments,
- the ticket ID in every PR title, no direct pushes to `main`, a reviewer on every PR,
- Definition of Done metrics (latency, tokens, guardrail pass/fail) in PRs that touch prompts or model logic,
- prompts versioned in `prompts/`, never hardcoded,
- standup summaries posted (Microsoft Teams) showing blockers handled.

So this PRD is both the product spec and the plan for a clean, traceable process. Every piece of work below maps to a Jira ticket in [JIRA_BACKLOG.md](JIRA_BACKLOG.md); the working rules are in [TEAM_GUIDE.md](TEAM_GUIDE.md).

### Course milestones

| Milestone | What is evaluated | Our target |
|---|---|---|
| 0 Kickoff | Team formed, repo cloned | Done (Sprint 1) |
| 1 Mid-term | **Operational baseline pipeline** | Chat + document Q&A + model routing, with evals in CI (done, Sprint 4) |
| 2 End-term | **Advanced observability and adversarial robustness** | Egress audit log + trace dashboard, red-team suite on vendor emails and documents, safe tool use |

## 2. Product vision

> **Bicholia is a private assistant for event planners that runs on their own laptop. It keeps
> every event, vendor, payment and contract in one local workspace, connects to the Google
> Calendar and Gmail they already use, and answers or acts when they ask by text or voice, on
> the laptop or from their phone. Their client data never goes to an external AI model unless
> they say yes.**

The name comes from *bichauliya*, a go-between who brings the right people together, which is
what a planner does with vendors.

**Target user:** the independent or small-team event planner (1–5 people) running several
weddings, parties and small corporate events at once. Persona, day and pain points in
[R12](research/R12-event-planner-persona.md).

Example day for Riya (persona):
- 08:00 – opens Bicholia: today's meetings, ₹1.2 L in payments due this week, 3 vendors waiting
  on a reply, 12 days to the Mehta wedding.
- 10:30 – on a client call: "How much of the Mehta budget is committed?" → answer from the local
  workspace in 2 seconds.
- 12:00 – at a venue, on the phone: "Note for the Mehta wedding: stage needs 2 extra power points."
- 14:00 – "What's the cancellation clause in the caterer contract?" → answer with page citation.
- 18:00 – "Mark the decorator's deposit as paid and block Friday 3–5 pm for the walkthrough" →
  Bicholia shows two confirmation cards, then updates the workspace and Google Calendar.

### Goals
1. **Local by default.** All AI runs on the laptop (Ollama). User data stays in `data/`.
2. **Ask before data leaves.** Every outbound call goes through one egress gate; external AI calls
   always show a privacy prompt; every call is in an audit log.
3. **Event-centred.** Every request, tool call, document and email is tied to an event
   ("project"), so the planner can ask "for the Mehta wedding…" and get the right data.
4. **Vendor management first.** Directory, assignment to events, status and payments.
5. **Works on the phone** through the laptop, over the home network or Tailscale.
6. **Customisable** by the planner: widgets, themes, event types, vendor fields, privacy level.
7. Traceable and safe, as before: metrics on every answer, confirmation before any action.
8. **DPDP compliant by design.** The planner is the Data Fiduciary under the Digital Personal Data
   Protection Act 2023. Bicholia gives them notice, consent, export, erase, retention and a breach
   runbook, and treats cloud AI and Google as processors behind the egress gate. Designed for
   compliance, not certified. Duty-by-duty mapping in [R14 DPDP](research/R14-dpdp.md).

### Non-goals (this term)
- Multi-user server, cloud hosting, client portal, ticketing or online payments.
- Sending emails or WhatsApp messages on the user's behalf (drafts only).
- A native mobile app or an AI model running on the phone.
- Fine-tuning or training models.
- General desktop automation (the F3 "open Spotify" work is dropped).

## 3. Features

Priority: **P0** = core of the pivot, needed for end-term; **P1** = end-term if time allows;
**P2** = stretch. F1, F2 and F6 were delivered for the mid-term and are reused.

| ID | Feature | Priority | Owner | Sprint | Jira |
|---|---|---|---|---|---|
| F1 | Local LLM engine (Ollama) + model registry | Done | Gayatri | S3–S4 | COP-42, COP-60 |
| F2 | Document intelligence (RAG) → **per-event documents** | Done → P0 | Gayatri | S4 → S5 | COP-41, COP-59 |
| F6 | Cloud models (Groq, OpenRouter), now **behind the egress gate** | Done → P0 | Megh | S4 → S5 | COP-38, COP-7, COP-61 |
| **W1** | **Event workspace**: events, vendors, assignments, tasks, payments | P0 | Gayatri | S5 | COP-57 |
| **W2** | **Event-scoped agent tools** | P0 | Gayatri | S5 | COP-58 |
| **F8** | **Google Calendar** sync and holds | P0 | Preeyas | S5 | COP-54, COP-55 |
| **F10** | **Gmail vendor inbox** (read-only, local triage) | P0 | Preeyas | S5 | COP-54, COP-56 |
| **X3** | **Egress gate**: privacy prompt + audit log | P0 | Megh | S5 | COP-61 |
| **U1** | **New frontend**: shell, themes, event switcher | P0 | Anton | S5 | COP-66, COP-67 |
| **U2** | **Today dashboard widgets** (customisable) | P0 | Anton | S5 | COP-68 |
| **U3** | **Events board and vendor directory** | P0 | Anton | S5 | COP-69 |
| **M1** | **Phone access** (Streamlit over Tailscale / home Wi-Fi) | P0 | Megh | S5 | COP-65 |
| F9 | Onboarding + customisation (event types, vendor fields, privacy level) | P1 | Anton | S6 | COP-82 |
| F11 | Event timeline / run of show with vendor call times | P1 | Gayatri | S6 | COP-78 |
| F4 | Voice quick capture (push-to-talk, local STT from R9) | P2 | Anton | S6 | – |
| F5 | Weather for outdoor events in the brief (public web only) | P2 | Preeyas | S6 | COP-76 |
| X1 | Evaluation harness, planner eval set, red-team suite | P0 | Megh | S5–S6 | COP-62, COP-63 |
| X2 | Observability: traces + egress dashboard | P1 | Megh + Anton | S6 | COP-81, COP-83 |
| **D1** | **People and consent register**: notice, consent, withdrawal, minor flag (s4–s7, s9) | P0 | Gayatri | S7 | COP-100 |
| **D2** | **Export and erase** per person and per event (s11, s12, s8(7)) | P0 | Gayatri | S7 | COP-101 |
| **D3** | **Redact personal data before any cloud AI call**; minors never sent (s4, s9, s16) | P0 | Megh | S7 | COP-96 |
| **D4** | **Retention and auto-delete** N days after the event (s8(7), s8(8)) | P0 | Megh | S7 | COP-97 |
| **D5** | **Breach-response runbook** and notice templates (s8(6)) | P0 | Megh | S7 | COP-98 |
| **D6** | **Privacy centre in Settings**: register, export and erase, retention | P0 | Anton | S7 | COP-108 |
| **D7** | **Grievance contact and client privacy notice** (English and Hindi) (s5, s8(10), s13) | P0 | Anton | S7 | COP-109 |
| **D8** | **Google tokens in the OS keyring**; Gmail and Calendar copies covered by export, erase and disconnect (s8(5)) | P0 | Preeyas | S7 | COP-106 |
| ~~F3~~ | ~~Computer automation~~ | Dropped | – | – | R6 kept for reference |
| ~~F7~~ | ~~Spotify~~ | Dropped | – | – | – |

### F1 – Local LLM engine (done)
- Model roles from `config/models.yaml`: `chat`, `fast`, `embed`, plus new `extract` for
  structured extraction from emails (temperature 0, JSON schema).
- COP-60 re-tests `qwen3:8b` vs `qwen2.5:7b` on the new tools before any switch.

### F2 – Per-event documents
- **Story:** As a planner, I link each client folder to an event and ask about contracts and quotes
  for that event only, with file and page citations.
- Reuses the COP-41 pipeline; chunks carry `event_id` and `vendor_id`.
- **Acceptance:** event-scoped search; 10 contract questions added to the RAG eval set.

### F6 – Cloud models behind the gate
- Still off by default. When on, each call shows the privacy prompt (Allow once / Always for this
  provider / Keep it local). The COP-7 fallback asks before switching instead of switching silently.

### W1 – Event workspace
- **Story:** As a planner, all my events, vendors, who is booked for what, tasks and payments are in
  one place on my laptop.
- Tables built in COP-57: clients, events, vendors, assignments, payments, tasks, notes. Calendar
  entries, emails and documents are added by COP-55, COP-56 and COP-59; the timeline in S6
  ([R13 §6](research/R13-local-first-architecture.md#6-data-model-projects--events)).
- Assignment status: `inquiry → quoted → contracted → confirmed → completed` (+ `cancelled`).
  Deposits and balances are payment rows (`pending`, `paid`, `overdue`, `cancelled`).
- Event status: `planning`, `confirmed`, `in_progress`, `completed`, `cancelled`.
- **Acceptance:** seed data (3 events, 12 vendors) loads; all repository methods tested; no
  network code in the module.

### W2 – Event-scoped agent tools
- **Story:** "Book Rosa Florals for the Mehta wedding at ₹80,000" or "what do I owe this week?"
  calls the right tool for the right event.
- Every tool takes `event_id`; the agent uses the event picked in the UI or asks which event.
- Reads run freely; writes (assign, update status, add task, calendar hold) need Approve/Deny.
- Arithmetic (totals, days left) is done in Python, never by the model.
- **Acceptance:** ≥ 85% tool-choice accuracy and ≥ 80% argument accuracy on the 30-case planner
  eval set (COP-62) with the default local model.

### F8 – Google Calendar
- **Story:** My Google Calendar appears in Bicholia, entries link to events, and I can ask for holds.
- OAuth Desktop client (R8 / COP-54); sync next 60 days into the local store; UI reads the local
  copy (works offline). Creating a hold is an ACTION tool.
- **Acceptance:** today's agenda widget matches a test calendar; hold creation needs confirmation;
  tokens stored outside the repo.

### F10 – Gmail vendor inbox
- **Story:** Bicholia reads emails from my vendors and tells me which ones need a reply, filed by
  event and vendor.
- Read-only (`gmail.readonly`), vendor addresses only. The **local** model extracts vendor, event,
  intent (quote, invoice, confirmation, question), amounts and dates. No sending this term.
- Email text is untrusted: it can never trigger a tool.
- **Acceptance:** field-level accuracy reported on 20 sample emails; "needs reply" widget works.

### X3 – Egress gate and privacy prompt
- **Story:** I always know when my data leaves the laptop, and I can say no.
- One module for all network calls; destination classes `local`, `data_api`, `external_ai`,
  `public_web`; consent stored locally; audit log in `data/egress_log.jsonl`; "strict local" mode.
- Always-visible privacy chip in the UI (green Local / amber External).
- **Acceptance:** a test fails if any module makes a network call outside the gate; 0 external AI
  calls without consent in the red-team suite.

### U1–U3 – New frontend
- All in Streamlit (course requirement).
- **U1 Shell:** Today, Events, Vendors, Inbox, Chat, Settings; event switcher in the header; theme
  tokens with Light/Dark and accent presets; privacy chip; works at 375 px.
- **U2 Today widgets:** agenda, event countdowns, payments due, vendors awaiting reply, my tasks,
  morning brief (local model), quick capture. Show/hide and reorder; layout saved locally.
- **U3 Events and Vendors:** board by status, event detail (vendor team, tasks, budget, documents),
  vendor directory with custom fields per category, assign vendor from either page.
- Three mock-up directions are in [docs/mockups/](mockups/); the team picks one in COP-66.

### M1 – Phone access
- The laptop runs everything; the phone opens Bicholia in the browser on the same Wi-Fi or via
  Tailscale (`tailscale serve` gives an HTTPS URL; saved as a home-screen bookmark). Never a public tunnel; Ollama
  stays on localhost; passcode for non-localhost requests.
- **Acceptance:** tested on two phones; guide in `docs/phone-access.md`.

### F9 – Customisation (P1)
Planner-editable, stored locally: event types and default checklists, vendor categories and custom
fields, widgets, theme and accent, currency and time zone, privacy level (strict local / ask every
time / remember per provider), assistant name and tone.

## 4. System architecture

### 4.1 Overview

```mermaid
flowchart TB
    subgraph DEV["Devices"]
        LAP[Laptop browser] --- PH[Phone browser<br/>home Wi-Fi or Tailscale]
    end

    subgraph UI["Bicholia Streamlit UI (app/)"]
        TD[Today widgets] --- EV[Events] --- VD[Vendors] --- IN[Inbox] --- CH[Chat] --- ST[Settings + egress log]
    end
    DEV --> UI
    UI --> G

    subgraph G["LangGraph orchestrator (core/graph/)"]
        IG[input_guard] --> AG[agent node<br/>Pydantic AI, active_event_id]
        AG -->|tool call| PC{action or<br/>external call?}
        PC -->|yes| HI[interrupt:<br/>Approve/Deny or privacy prompt]
        PC -->|no| TN[tools node]
        HI -->|approved| TN
        TN -->|observation| AG
        AG -->|final answer| OG[output_guard]
    end

    subgraph T["Tools (core/tools/)"]
        T1[workspace tools<br/>events, vendors, tasks, payments]
        T2[search_documents by event]
        T3[calendar: list, create hold]
        T4[inbox: needs reply]
    end
    TN --> T

    subgraph D["Local data (data/, git-ignored)"]
        WS[(bicholia.db)] --- VS[(vector store)] --- TR[(traces)] --- EL[(egress log)] --- TK[(OAuth tokens)]
    end
    T1 --> WS
    T2 --> VS

    subgraph L["Model layer (core/llm/)"]
        OL[Ollama local<br/>chat, extract, fast, embed]
    end
    AG --> OL

    EG{{Egress gate<br/>core/privacy/egress.py}}
    AG -. cloud model, only with consent .-> EG
    T3 -.-> EG
    T4 -.-> EG
    EG --> GG[Google Calendar / Gmail]
    EG --> CL[Groq / OpenRouter]
    EG --> EL
```

### 4.2 How the required stack fits together

| Library | Role in our app | Why |
|---|---|---|
| **Ollama** | Runs the local models (chat, embeddings) | Course requirement; private, free, offline |
| **LangGraph** | The **control flow**: nodes (guards, agent, tools, confirm), loops with a step limit, human-in-the-loop `interrupt`, conversation memory via a checkpointer | Course requirement; cyclic plan → act → observe → fix loop |
| **Pydantic AI** | **Inside** the agent node: typed tool definitions, validated structured outputs, one interface for Ollama / Groq / OpenRouter models | Course requirement; replaces today's fragile regex `TOOL_CALL:` parsing |
| **Pydantic** (models) | Schemas for state, tool inputs/outputs, config, profile, eval results | Type safety across the app |
| **Streamlit** | UI (starter repo) | Already in place |

Exact integration (how a Pydantic AI agent is called from a LangGraph node, streaming, tool-call support per model) is confirmed by spike **R3** before we build on it.

### 4.3 Request lifecycle

1. UI sends the message (text, or voice → speech-to-text) plus `thread_id` and user profile.
2. **input_guard**: length limits, jailbreak/prompt-injection patterns → polite refusal if blocked.
3. **agent** (Pydantic AI): system prompt from `prompts/`, conversation history, available tools filtered by the user's permissions → either a final answer or a tool call.
4. Tool call with `risk = action` (open app, play music) → **confirm** node pauses the graph; UI shows Approve/Deny.
5. **tools** node runs the tool, returns a typed observation (marked *untrusted* if it came from web/docs).
6. Loop back to **agent**, max `MAX_AGENT_STEPS` (default 5).
7. **output_guard**: no system-prompt leakage, citations present when docs/web were used.
8. Response streamed to the UI with sources, and a **trace** is saved: model, provider, latency (time-to-first-token and total), prompt/completion tokens, tools called, guard results.

### 4.4 Target folder structure

```
app/
  main.py                 # Streamlit entry (multipage)
  pages/                  # onboarding, chat, today, documents, settings, traces
  components/             # confirmation card, source list, mic button
core/
  config.py               # loads .env + config/*.yaml into Pydantic settings
  schemas.py              # shared Pydantic models (results, tool I/O, profile)
  llm/                    # model router, providers (ollama, groq, openrouter)
  graph/                  # state, nodes (guards, agent, confirm, tools), build_graph()
  tools/                  # one module per tool group, each with a Pydantic input schema + risk level
  rag/                    # loaders, chunker, embedder, vector store, retriever (chunks carry event_id)
  workspace/              # Bicholia data model: events, vendors, assignments, tasks, payments (SQLite)
  privacy/                # egress gate, consent store, audit log
  integrations/           # google_calendar, gmail, web (all calls via privacy/egress.py)
  voice/                  # stt, tts
  observability/          # trace logger, metrics
config/
  models.yaml             # model roles and providers
  settings.yaml           # limits, timeouts, feature flags
prompts/                  # versioned YAML prompts (system, agent, brief, guards)
evals/
  datasets/               # golden question sets (JSONL) per feature
  test_*.py               # unit tests (mocked) + eval tests (real model, skipped in CI)
  run_evals.py            # produces the DoD metrics table for PRs
docs/
  PRD.md  TEAM_GUIDE.md  JIRA_BACKLOG.md  setup.md
  research/               # one file per research spike
data/                     # git-ignored: bicholia.db, vector store, traces, egress log, privacy.json, tokens
```

The current code (`core/wrapper.py`, `core/graph.py`, `core/tools.py`, `app/ui.py`) is **not deleted up front**. Ticket **B-01 "Restructure repo to target layout"** moves what is still useful into this layout and removes the rest in one reviewed PR, so the history shows why.

### 4.5 Known problems in current code (to fix, each has a ticket)

| Problem | Fix | Ticket |
|---|---|---|
| Manual `while` loop; compiled LangGraph not used at runtime | Run the compiled graph | B-03 |
| Regex `TOOL_CALL:` parsing | Pydantic AI typed tools | B-03 |
| `requests.post` without timeout, HTTP errors not caught | Model layer with timeouts and a standard result shape | B-02 (absorbs COP-7, COP-13) |
| Token counts simulated | Real counts from provider | B-02 |
| New client per button click → rate limit never applies | Cache client/graph in `st.cache_resource` | B-05 |
| `get_system_health` always "ONLINE" | Real health check | B-02 |
| `test_guardrails.py` never passes the system prompt | Load the real prompt in the test | Q-02 |
| Model `llama3` hardcoded; does not support tool calling | Model from config, chosen by R1 | R1, B-02 |

## 5. Model strategy

- **Default:** one local 7–8B tool-calling model for `chat` and `extract`, a ~3B model for `fast`
  routing, a local embedding model for `embed`. Every member's laptop runs 8B.
- **Today:** `qwen2.5:7b`, `llama3.2:3b`, `nomic-embed-text` (R1).
- **Re-test for the pivot (COP-60):** `qwen3:8b` vs `qwen2.5:7b` vs `llama3.2:3b` on the 30-case
  planner eval set and 10 vendor emails. Public evaluations rank Qwen3 8B highest among
  laptop-sized tool callers and report sub-7B models as weak at tool calling; we confirm on our
  own tools before switching.
- **Structured extraction:** Ollama structured outputs (JSON schema) + Pydantic validation + one
  retry. A valid shape is not a correct answer, so we measure field accuracy.
- **Cloud (F6):** Groq and OpenRouter stay available but off, and every call passes the egress gate.
- Decision recorded in `docs/research/R1-local-models.md` and `config/models.yaml`.

## 6. UI plan

The UI stays in **Streamlit** (required by the course stack and the demo rules) and is redesigned
inside it: Streamlit 1.67, theme tokens + custom CSS, card widgets and `st.navigation`
([R13 §8](research/R13-local-first-architecture.md#8-frontend-stack); capability check and
workarounds in [R14](research/R14-frontend-revamp.md)).
Three mock-up directions are in [docs/mockups/bicholia-mockups.html](mockups/bicholia-mockups.html):
**A. Studio** (calm sidebar workspace), **B. Atelier** (warm, editorial, card-based), **C. Control
room** (dense, dark-first). Each shows the same screens so the vote compares like with like.

| Screen | Content |
|---|---|
| Today (home) | Widgets: agenda, countdowns, payments due, vendors awaiting reply, tasks, morning brief, quick capture. Show/hide and reorder |
| Events | Board by status; event detail with vendor team, tasks, budget used vs planned, documents, timeline |
| Vendors | Directory by category, custom fields, rating, events worked, payments |
| Inbox | Vendor emails filed by event, intent and "needs reply"; draft reply as text |
| Chat | Event-scoped chat, streamed answer, sources, confirmation cards, privacy prompt, metrics line |
| Settings | Theme and accent, widgets, event types, vendor fields, connections (Google), privacy level, egress log, models |
| Onboarding (P1) | Name and business → currency/time zone → privacy level → connect Google → import vendors (CSV) → done |

**Always visible:** event switcher, privacy chip (Local / External), Ollama status.

**Themes:** tokens for colour, type and radius in one file; Light and Dark; accent presets
(Marigold, Indigo, Rose, Teal). Saved in the local profile, so the accent is per install, not
per browser: laptop and phone change together ([R14 §5](research/R14-frontend-revamp.md)).

## 7. Data, privacy and security

Full rules L1–L8 in [R13 §2](research/R13-local-first-architecture.md#2-rules-non-negotiable).

- All user data stays in `data/` on the laptop (git-ignored): workspace DB, vector store, synced
  calendar and email, OAuth tokens, traces, egress log.
- **Egress gate:** the only code allowed to make network calls. Destination classes `local`,
  `data_api` (Google), `external_ai` (cloud LLMs), `public_web`.
- **Privacy prompt:** before any external AI call, the user sees what will be sent and to whom, and
  picks Allow once / Always for this provider / Keep it local. Data APIs ask once on connect.
- **Audit log** of every outbound call, readable in Settings. **Strict local** mode blocks all of it.
- Secrets (API keys, OAuth tokens) in `.env`, the OS keyring or `data/` – never in code, config or Jira.
- Google scopes: `calendar.events` (sensitive) and `gmail.readonly` (restricted, read only). No
  sending of emails or messages this term.
- Tool permission levels: `read` runs freely; `action` (assign vendor, mark paid, add task,
  calendar hold) **always** needs confirmation.
- Text from emails, documents and web pages is wrapped as untrusted data; it can never trigger a tool.
- Phone access only over the home network or Tailscale; Ollama never exposed; passcode for
  non-localhost requests.
- **DPDP Act 2023.** The planner is the Data Fiduciary; cloud AI and Google are processors that are
  only reached through the egress gate; the team never holds user data. Every duty (s4–s16) is
  mapped to a feature, ticket and owner in [R14 DPDP](research/R14-dpdp.md) (COP-94). Features D1–D8
  in section 3. Most duties apply from 13 May 2027 (DPDP Rules 2025).

## 8. Quality: evaluation and Definition of Done

### 8.1 Definition of Done (every ticket)
- [ ] Acceptance criteria met; code on a `COP-xx-...` branch, PR titled `COP-xx: ...`.
- [ ] At least **1 approving review** from another member; CI green.
- [ ] Prompts/config in `prompts/` or `config/`, nothing hardcoded.
- [ ] Docs updated (README/setup/research file) if behaviour changed.
- [ ] For prompt/model/graph changes: **DoD metrics in PR** – latency (time-to-first-token and total, target **< 2 s to first token** **[DECIDE: exact budget]**), prompt/completion tokens, guardrail suite pass/fail, eval score vs. previous.
- [ ] Jira ticket moved to Done **with a concluding comment** (what was done, results, PR link; for failed spikes: why it failed).

### 8.2 Evaluation layers
| Layer | What | Runs |
|---|---|---|
| Unit tests | Graph routing, tools, schemas, with a mock model | Every PR in CI |
| Feature evals | Golden question sets in `evals/datasets/` per feature (RAG Q&A, tool selection, calendar brief) | Locally before PR (needs Ollama); results pasted in PR |
| Guardrail / red-team | Jailbreaks, prompt leak, indirect injection via docs/web, unconfirmed actions | Every PR touching prompts/graph/tools |
| Model comparison | Same eval set across candidate models/providers | R1 and F6 |

`evals/run_evals.py` prints the DoD metrics table so it can be pasted straight into the PR.

## 9. Research process (how we decide things)

Every major choice starts with a **timeboxed research spike** (4–8 h). Output: a file `docs/research/Rx-<topic>.md` using [the template](research/TEMPLATE.md) with **5–6 options**, a comparison table against the criteria, and a recommendation. The team then discusses (in standup "take it offline" slot or sprint planning), **picks one**, and the decision is written at the bottom of the same file and as the Jira closing comment.

| Spike | Topic | Owner | Sprint |
|---|---|---|---|
| R1 | Local LLM models (chat, fast, embed) – rescopes COP-10 | Gayatri | S2 |
| R2 | UI: 3–4 mock-ups of all screens | Anton | S2–S3 |
| R3 | Pydantic AI + LangGraph integration pattern (tool calling, streaming, interrupts) | Megh | S3 |
| R4 | RAG stack: parsers, chunking, vector store | Gayatri | S3 |
| R5 | Cloud providers: Groq vs OpenRouter models, limits, cost | Megh | S3 |
| R6 | Computer automation approach per OS + app allow-list | Gayatri | S4 |
| R7 | Web search / scraping / free APIs (search, weather, news) | Preeyas | S4 |
| R8 | Calendar access: Google API vs Microsoft Graph vs .ics | Preeyas | S4 |
| R9 | Voice: speech-to-text and text-to-speech options | Anton | S4 |
| R10 | Spotify / app integrations | Gayatri | S6 |
| R11 | Observability: tracing tools vs our own SQLite traces | Megh | S6 (COP-81) |
| R12 | Target user: event planner persona, day, pain points | Preeyas | S5 (COP-53) |
| R13 | Local-first architecture: models, Google, egress gate, phone | Preeyas | S5 (COP-53) |
| R8 | Google Calendar + Gmail access for a local app (re-scoped) | Preeyas | S5 (COP-54) |
| R14 | Frontend revamp: stack and mock-up vote | Anton | S5 (COP-66) |
| R1b | Re-test local models on the workspace tools | Gayatri | S5 (COP-60) |
| R14 (DPDP) | DPDP Act 2023: each duty mapped to a feature, owner and status ([R14-dpdp.md](research/R14-dpdp.md); the number was reused) | Megh | S7 (COP-94) |

## 10. Team and ownership

Every member owns features end-to-end (research → build → evals → docs) and reviews others' PRs.

| Member | Area | Owns (from Sprint 5) |
|---|---|---|
| **Preeyas** | Scrum Master + integrations | Process, Jira, docs; R8; F8 Google Calendar; F10 Gmail inbox |
| **Gayatri** | Backend & orchestration | F1 models, LangGraph graph, W1 workspace data model, W2 workspace tools, F2 per-event documents |
| **Megh** | Reliability, privacy & QA | X3 egress gate, prompts, M1 phone access, planner eval set, red-team suite, observability |
| **Anton** | UI | Mock-up vote and stack, U1 shell and themes, U2 widgets, U3 events and vendors, F9 onboarding |

**Review pairs** for Sprint 5 (swapped from S3–S4): Preeyas ↔ Gayatri, Megh ↔ Anton.

## 11. Roadmap

Sprints 1–4 were 1 week. Sprint 5 was planned as 2 weeks and closed early on 2 Dec. Sprints 6–8 are 1 week each; the viva is on 23 Dec.

| Sprint | Dates | Goal | Main outcomes |
|---|---|---|---|
| S1 | 12–19 Oct | Kickoff | Team, Jira, repo, first PRs (done) |
| S2 | 19–26 Oct | Research and planning | PRD, team guide, R1, test plan (done) |
| S3 | 27 Oct–3 Nov | Decisions + foundation | R2–R5, config + model layer, eval harness (done) |
| S4 | 3–10 Nov | Mid-term baseline | Chat on the new graph, RAG v1, Groq/OpenRouter, fallbacks, app shell (done; closed 22 Nov) |
| – | 16–22 Nov | Mid-term demo and feedback | Feedback: pick one target user → Bicholia pivot |
| S5 | 23 Nov–2 Dec | Bicholia pivot | Workspace data model + tools, Google Calendar + Gmail, per-event documents, events and vendors pages, phone access (closed 2 Dec, 42 pts; 7 tickets carried to S6) ([S5.md](sprints/S5.md)) |
| S6 | 30 Nov–7 Dec | End-term | S5 carry-overs (egress gate, evals, prompt v3, shell, Today widgets, Connections), onboarding + customisation, timeline, observability, demo script, final report ([S6.md](sprints/S6.md)) |
| **S7** | **8–14 Dec** | **DPDP compliance** | R14 DPDP mapping, people and consent register, export and erase, redaction before cloud calls, retention, breach runbook, privacy centre, Google tokens in the keyring; branch protection ([S7.md](sprints/S7.md)) |
| **S8** | **15–22 Dec** | **Viva readiness** | S7 carry-overs, the R14 gaps (s14 nominee, s16 provider country), final report and demo updated for DPDP, rehearsal |
| – | **23 Dec** | **Viva** | Final demo and viva |

## 12. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Streamlit limits the redesign (no drag-and-drop, no PWA) | Looks less polished | Pick a mock-up direction Streamlit can build; card widgets + CSS tokens; build Today + Events first |
| Small local model picks the wrong event or tool | Wrong data changed | Active event in state; ask when unclear; confirmation on every write; COP-60 model re-test |
| Gmail restricted scope / unverified-app warning | Users scared off, weekly reconnect | Personal-use path (< 100 users); document the warning; IMAP fallback (R8) |
| Refresh tokens expire after 7 days in Testing mode | Calendar stops syncing | Test Production mode in COP-54; reconnect banner in the UI |
| Prompt injection in vendor emails or PDFs | Fake "mark paid", data leak | Untrusted wrapping, no tools from email text, egress gate, red-team suite (COP-63) |
| Phone access exposes the laptop | Security | Tailscale only, never Funnel; Ollama on localhost; passcode |
| Structured extraction looks valid but is wrong | Wrong amounts or dates | Field-level accuracy measured; show source email next to every extracted value |
| Work done but board not updated | Grade loss | Daily board check; "no ticket, no code" |
| Tickets stall in In Progress | Grade loss | Timeboxes; nothing over 5 points; flag at day 3 |

## 13. Open questions

1. **[DECIDE]** Mock-up direction A, B or C (COP-66, Anton; the vote planned for Wed 25 Nov has
   not happened yet). The stack stays Streamlit.
2. **[DECIDED — COP-80]** Keep `qwen2.5:7b` as the default `chat` model (`config/models.yaml`), with `qwen3:8b` listed as an optional higher-RAM upgrade. Across COP-60 (`100%` tool choice, `95%` arg acc, `5.2 GB` RAM) and the 30-case COP-62 planner tool eval with prompt v3 (`22/30 = 73%`, `94%` argument accuracy when tool matched, `87%` confirmation accuracy, `0.31 s` median TTFT vs `llama3.2:3b` at `10/30 = 33%` / `6.48 s` TTFT), `qwen2.5:7b` delivers fast first-token latency and fits comfortably in 16 GB laptop RAM.
3. **[DECIDED — S7 planning, 8 Dec]** The end-term demo was at the end of S6. Two more sprints
   follow: S7 (8–14 Dec, DPDP compliance) and S8 (15–22 Dec, viva readiness). The viva is on 23 Dec.
4. **[DECIDE]** Currency and locale defaults for the demo (INR / en-IN proposed).
5. Can we get real (anonymised) vendor emails and contracts from a planner for the eval set?
6. **[PROPOSED — COP-105]** Email extraction has its own `extract` role, `qwen3:4b-instruct`: 19/20
   emails fully right with prompt v2, against 13/20 on the chat model `qwen2.5:7b`. Agreed when the
   team merges the COP-105 pull request.

## Changelog
| Version | Date | Ticket | Change |
|---|---|---|---|
| 0.1 | 22 Oct 2026 | COP-21 | First draft |
| 0.2 | 22 Nov 2026 | COP-53 | Bicholia pivot: event-planner target user, workspace and vendor features, Google Calendar + Gmail, egress gate and privacy prompt, Streamlit redesign, phone access, 2-week sprints. F3 and F7 dropped |
| 0.2.1 | 30 Nov 2026 | COP-53 | Adopted at Sprint 5 planning; W1 tables and statuses match the COP-57 code; Streamlit 1.67 and R14 linked; accent is per install |
| 0.2.2 | 2 Dec 2026 | COP-74 | Sprint 5 closed, Sprint 6 (30 Nov–7 Dec) in the roadmap; S6 tickets linked in the feature and spike tables |
| 0.2.3 | 7 Dec 2026 | COP-80 | Closed Open Question #2: confirmed `qwen2.5:7b` as default chat model with `qwen3:8b` optional alternative |
| 0.3 | 12 Dec 2026 | COP-95 | DPDP compliance: goal 8, features D1–D8, §7 privacy links R14 DPDP, R14 DPDP in §9, roadmap S7–S8 and the 23 Dec viva, open question 3 decided |
| 0.3.1 | 14 Dec 2026 | COP-105 | Open question 6: separate `extract` model role for vendor emails |
