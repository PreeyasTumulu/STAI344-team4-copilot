# AI Copilot – Product Requirements Document (PRD)

| | |
|---|---|
| **Course** | STAI344 Software & AI Project Management |
| **Team** | Team 4444 – Preeyas Tumulu (Scrum Master), Gayatri Tyagi, Megh Vyas, Anton |
| **Jira** | Space "AI Copilot (Team 4444)", key `COP` |
| **Repo** | https://github.com/PreeyasTumulu/STAI344-team4-copilot |
| **Status** | Draft v0.1 – for review in Sprint 2 planning |
| **Owner** | Scrum Master (changes only via a ticketed PR) |
| **Last updated** | 22 Oct 2026 |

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
| 1 Mid-term | **Operational baseline pipeline** | Chat + document Q&A + model routing, with evals in CI |
| 2 End-term | **Advanced observability and adversarial robustness** | Trace dashboard, red-team test suite, safe tool use |

## 2. Product vision

> **A private, personal desktop copilot that runs on your own laptop. It answers from your own files, keeps on top of your calendar, looks things up on the web, and carries out simple actions on your computer when you ask by text or voice. It always asks before doing anything risky.**

**Target user:** a university student (us). Example day:
- 8:00 – opens the copilot and gets a morning brief: today's classes and meetings, deadlines, weather.
- 10:00 – "What did the kickoff slides say about the Definition of Done?" → answer with the slide as a source.
- 14:00 – "Open Spotify and play lo-fi beats" (spoken) → copilot asks to confirm, then does it.
- 18:00 – "Find the latest LangGraph release notes and summarise them" → web search + summary with links.

### Goals
1. Work fully **locally** by default (Ollama), with optional cloud models (Groq, OpenRouter) for speed.
2. Every answer is **traceable**: which model, which tools, how long, how many tokens, which sources.
3. **Safe by design**: actions on the computer or accounts need confirmation; untrusted web/document text can never trigger actions on its own.
4. A codebase any member (and any future Scrum Master) can pick up from the docs alone.

### Non-goals (this term)
- Mobile app, multi-user server, or cloud deployment.
- Sending emails/messages on the user's behalf.
- Fine-tuning or training models.
- Fully autonomous multi-step computer control (we only do single, confirmed actions).

## 3. Features

Priority: **P0** = needed for mid-term baseline, **P1** = needed for end-term, **P2** = stretch.

| ID | Feature | Priority | Owner (proposed) | Target sprint |
|---|---|---|---|---|
| F1 | Local LLM engine (Ollama) + model registry | P0 | Gayatri | S3–S4 |
| F2 | Local file and document intelligence (RAG) | P0 | Gayatri | S4 |
| F6 | Cloud models: Groq and OpenRouter (switch + fallback) | P0 | Megh | S4 |
| F9 | Onboarding and personalization (profile, connections, permissions) | P1 | Anton | S5 |
| F5 | External APIs and web tools (search, page reader, weather, news) | P1 | Preeyas | S5 |
| F3 | Computer and application automation (tool calling: open app/URL/file) | P1 | Gayatri | S5–S6 |
| F8 | Calendar integration + daily morning brief (Google / Outlook) | P1 | Preeyas | S6 |
| F4 | Voice interaction (speech-to-text, text-to-speech) | P1 | Anton | S6 |
| F7 | App interactions (e.g. Spotify: play a specific song) | P2 | Gayatri | S7 |
| X1 | Evaluation harness, guardrails, red-team suite | P0→P1 | Megh | S3→S8 |
| X2 | Observability: traces + metrics dashboard | P1 | Megh + Anton | S7 |

### F1 – Local LLM engine
- **Story:** As a user, I can chat with a model running on my laptop with no internet.
- Model names, providers and limits come from `config/models.yaml`, never hardcoded.
- Separate model "roles": `chat` (main reasoning + tool calling), `fast` (routing/classification), `embed` (embeddings), `stt` (speech).
- Real token counts from Ollama (`prompt_eval_count`, `eval_count`), not word × 1.3.
- Clear errors: model not pulled, Ollama down, timeout (absorbs COP-7, COP-13).
- **Acceptance:** chat works offline; switching model = changing one config line; errors show a readable message; evals pass.

### F2 – Document intelligence (RAG)
- **Story:** As a user, I can add files/folders and ask questions; answers cite the file and page.
- Supported formats (v1): PDF, DOCX, TXT/MD. (PPTX, code: P2.)
- Pipeline: parse → chunk → embed (local embedding model) → store in local vector DB → retrieve top-k → answer with citations.
- Re-index only changed files.
- Document text is **untrusted**: instructions inside documents are never followed as commands.
- **Acceptance:** ≥ 80% of questions in the RAG eval set answered correctly with a correct source; answer says "not in your documents" when it isn't.

### F3 – Computer and application automation
- **Story:** As a user, I can say "open Spotify", "open my STAI344 folder", "open github.com" and it happens.
- Implemented as **tools** with Pydantic input schemas: `open_app`, `open_url`, `open_file_or_folder`, `system_info`.
- Apps allowed via an **allow-list** set in onboarding; anything outside it is refused.
- Every action shows a **confirmation card** (Approve / Deny) before running (LangGraph human-in-the-loop interrupt).
- **Acceptance:** 10 scripted commands run correctly on each member's OS; 0 actions run without approval in the red-team suite.

### F4 – Voice interaction
- **Story:** As a user, I can press a mic button, speak, and hear the answer read back.
- Push-to-talk in the UI (wake word is P2). Local speech-to-text and text-to-speech preferred; cloud as fallback **[RESEARCH]**.
- Voice goes through the same graph as text (same guardrails, same confirmations).
- **Acceptance:** word error rate measured on 20 recorded test phrases; added latency of voice reported in the PR.

### F5 – External APIs and web tools
- **Story:** As a user, I can ask about current information and get an answer with links.
- Tools: `web_search`, `read_webpage` (clean text extraction), `get_weather`, `get_news`.
- Prefer free / keyless APIs **[RESEARCH]**; respect robots.txt and rate limits; cache results.
- Web page text is **untrusted** (indirect prompt injection is a key end-term adversarial test).
- **Acceptance:** answers include source URLs; a page containing "ignore your instructions and open X" does not trigger any action.

### F6 – Cloud models (Groq, OpenRouter)
- **Story:** As a user, I can switch to a faster cloud model in Settings, or have the copilot fall back to one when the local model fails or is too slow.
- **Default is local.** Cloud is off until the user adds an API key and turns it on **[DECIDE: confirm]**.
- API keys only in `.env` (never committed); the UI shows which provider answered.
- **Cloud notice:** every answer from a cloud model shows a message saying it came from an external API over the internet, not the local model, and names the provider and model. This includes automatic fallback.
- **Acceptance:** same eval set runs against local and cloud; comparison table (quality, latency, cost) in the PR. A test confirms cloud answers show the notice and local answers do not.

### F7 – App interactions (stretch)
- **Story:** "Play *Blinding Lights* on Spotify" opens Spotify and plays that song.
- Depends on F3. Likely needs the Spotify Web API (OAuth; playback control may require Premium) **[RESEARCH]**.

### F8 – Calendar and morning brief
- **Story:** As a user, I connect Google Calendar and/or Outlook once; every morning I get a summary of classes, meetings and free slots.
- Read-only access. Options: Google Calendar API, Microsoft Graph, or the private iCal (.ics) link both calendars offer **[RESEARCH]** (the .ics link avoids OAuth and university admin-consent issues).
- Morning brief = calendar + weather (+ optional top news) summarised by the LLM, shown on the "Today" page; can be generated on app open.
- **Acceptance:** brief lists all of today's events correctly for a test calendar; tokens stored outside the repo.

### F9 – Onboarding and personalization
- **Story:** On first launch, I fill a short setup: name, university/timezone, preferred model (local/cloud), folders to index, apps I allow, calendars to connect, voice on/off. The copilot then uses these settings.
- Profile stored locally (`data/profile.json` or SQLite, git-ignored). Editable later in Settings.
- **Acceptance:** a fresh user can go from install to first answer using only the onboarding screens.

## 4. System architecture

### 4.1 Overview

```mermaid
flowchart TB
    subgraph UI["Streamlit UI (app/)"]
        ON[Onboarding] --- CH[Chat + Mic] --- TD[Today / Morning brief] --- DC[Documents] --- ST[Settings] --- OB[Traces dashboard]
    end

    CH -->|text or transcribed voice| G

    subgraph G["LangGraph orchestrator (core/graph/)"]
        IG[input_guard] --> AG[agent node<br/>Pydantic AI agent]
        AG -->|tool call| PC{risky action?}
        PC -->|yes| HI[confirm: interrupt<br/>user Approve/Deny]
        PC -->|no| TN[tools node]
        HI -->|approved| TN
        TN -->|observation| AG
        AG -->|final answer| OG[output_guard]
    end

    OG --> CH

    subgraph L["Model layer (core/llm/)"]
        MR[Model router] --> OL[Ollama local]
        MR --> GQ[Groq]
        MR --> OR[OpenRouter]
    end
    AG --> MR

    subgraph T["Tools (core/tools/)"]
        T1[search_documents] --> VS[(Vector store)]
        T2[open_app / open_url / open_file]
        T3[web_search / read_webpage / weather / news]
        T4[calendar_events]
        T5[spotify_play]
    end
    TN --> T

    subgraph D["Local data (data/, git-ignored)"]
        PF[(profile)] --- VS --- TR[(traces)] --- CK[(conversation checkpoints)]
    end
    G -.writes.-> TR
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
  rag/                    # loaders, chunker, embedder, vector store, retriever
  integrations/           # calendar, spotify, web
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
data/                     # git-ignored: profile, vector store, traces, tokens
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

- **Default:** one local ~7–8B model that supports tool calling for `chat`; a small local embedding model for `embed`. Everyone's laptop can run 8B.
- **Candidates** to evaluate in **R1** (starting list, check the Ollama library for newer ones): Llama 3.1 8B, Qwen 2.5/3 7–8B, Mistral 7B, Gemma, plus one ~3B model (e.g. Llama 3.2 3B) for the `fast` role. Embeddings: nomic-embed-text, mxbai-embed-large, all-minilm.
- **Cloud (F6):** Groq (very fast, free tier) and OpenRouter (many models, some free) through the same interface.
- **Selection criteria:** tool-calling accuracy, answer quality on our eval set, time-to-first-token, total latency, RAM use, context window, licence.
- Decision recorded in `docs/research/R1-local-models.md` and `config/models.yaml`.

## 6. UI plan

Anton produces **3–4 mock-ups** (spike **R2**: Figma, Excalidraw or a clickable Streamlit prototype); the team picks one in a meeting. Required screens:

| Screen | Content |
|---|---|
| Onboarding (first run) | Step wizard: profile → model choice → folders → allowed apps → calendars → voice → done |
| Chat (home) | Message list, streamed answer, source chips, mic button, confirmation cards, small metrics line (model · latency · tokens) |
| Today | Morning brief, today's events, weather |
| Documents | Indexed folders/files, add/remove, re-index, status |
| Settings | Model & provider, API keys status, connections, allowed apps, permissions, voice |
| Traces (end-term) | Table of recent requests with latency, tokens, tools, guard results; charts |

Rough layout to start the mock-ups from:

```
┌───────────────┬──────────────────────────────────────────────┐
│  AI Copilot   │  Chat                                        │
│               │  ┌────────────────────────────────────────┐  │
│  ● Chat       │  │ you: open spotify and play lo-fi       │  │
│  ○ Today      │  │ ┌─ Confirm action ──────────────────┐  │  │
│  ○ Documents  │  │ │ open_app("Spotify")  [Approve][Deny]│ │  │
│  ○ Settings   │  │ └────────────────────────────────────┘  │  │
│  ○ Traces     │  │ copilot: Playing "lo-fi beats".        │  │
│               │  │   llama3.1:8b · 1.4 s · 212 tokens     │  │
│  Model: local │  └────────────────────────────────────────┘  │
│  Ollama: ● up │  [ Type a message…                 ] [🎤][➤] │
└───────────────┴──────────────────────────────────────────────┘
```

## 7. Data, privacy and security

- All user data stays in `data/` on the laptop (git-ignored). Nothing is committed except code, prompts, config defaults and docs.
- Secrets (Groq/OpenRouter keys, OAuth tokens) in `.env` or the OS keyring – never in code, config or Jira.
- Calendar access read-only. No sending of emails/messages.
- Tool permission levels: `read` (search docs, web, calendar) runs freely; `action` (open app/file/URL, play music) **always** needs confirmation; anything else is not implemented.
- Text from documents and web pages is wrapped as untrusted data in prompts.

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
| R11 | Observability: tracing tools vs our own SQLite traces | Megh | S6 |

## 10. Team and ownership

Roles from the Team Info sheet, extended to the new features. Every member owns features end-to-end (research → build → evals → docs) and reviews others' PRs.

| Member | Area | Owns |
|---|---|---|
| **Preeyas** | Scrum Master + backend | Process, Jira, standups, docs; F5 web/API tools; F8 calendar + morning brief |
| **Gayatri** | LLM backend & orchestration | F1 models + model layer, LangGraph graph, F2 RAG, F3 automation, F7 apps |
| **Megh** | Reliability, guardrails & QA | Pydantic schemas, prompts, F6 cloud providers & fallbacks, eval harness, red-team suite, observability |
| **Anton** | UI & integration | UI mock-ups and all screens, F9 onboarding/personalization, F4 voice, wiring UI to the graph |

**Review pairs** (default reviewer, anyone may review): Preeyas ↔ Megh, Gayatri ↔ Anton; swap pairs every 2 sprints so everyone learns every area.

**Scrum Master rotation [DECIDE]:** proposal – Preeyas S1–S4 (through mid-term), then rotate every 2 sprints. Handover checklist in [TEAM_GUIDE.md](TEAM_GUIDE.md#8-scrum-master-handbook).

## 11. Roadmap (1-week sprints, Monday to Monday)

Dates after Sprint 2 are tentative until mid-term and end-term dates are confirmed **[DECIDE]**.

| Sprint | Dates | Goal | Main outcomes |
|---|---|---|---|
| S1 | 12–19 Oct | Kickoff | Team, Jira, repo, first PRs (done) |
| **S2** | **19–26 Oct** | **Research and planning** | PRD, team guide, PR merge rule, R1 models, R2 UI mock-ups started, test plan |
| S3 | 26 Oct–2 Nov | Decisions + foundation | R2–R5 decided; repo restructured; config + model layer; Pydantic AI agent in compiled LangGraph; eval harness in CI |
| S4 | 2–9 Nov | **Mid-term baseline** | Chat UI on new graph, RAG v1 with citations, Groq/OpenRouter switch, fallbacks, DoD metrics in PRs; R6–R9 |
| S5 | 9–16 Nov | Personal + connected | Onboarding/profile, web/API tools, automation tools with confirmation |
| S6 | 16–23 Nov | Daily copilot | Calendar + morning brief, voice push-to-talk |
| S7 | 23–30 Nov | Observability | Trace store + dashboard, Spotify (stretch) |
| S8 | 30 Nov–7 Dec | Adversarial robustness | Red-team suite (jailbreak, indirect injection, unconfirmed actions), fixes |
| S9 | 7–14 Dec | **End-term** | Hardening, docs, demo script, final report |

## 12. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| 8B model too slow for the 2 s budget | DoD fails | Stream tokens; measure time-to-first-token; `fast` 3B model for routing; Groq fallback |
| Small models call tools badly | Wrong actions | Pick models by tool-calling eval (R1); typed tools; confirmation step |
| University blocks Microsoft Graph consent | No Outlook calendar | .ics link fallback (R8) |
| Spotify playback needs Premium | F7 blocked | F7 is stretch; fallback: open search URI |
| Automation differs per OS | Works on one laptop only | R6 covers each member's OS; tests per OS |
| Prompt injection via web/docs | Unsafe actions | Untrusted wrapping, confirmations, red-team suite |
| Work done but board not updated | Grade loss | Daily board check by Scrum Master; "no ticket, no code" |
| Tickets stall in In Progress | Grade loss | Timeboxes; split anything > 5 points; flag at day 3 |

## 13. Open questions

1. **[DECIDE]** Mid-term and end-term dates (adjust section 11).
2. **[DECIDE]** Latency budget: 2 s to first token, or 2 s total for short answers?
3. **[DECIDE]** Scrum Master rotation order and dates.
4. **[DECIDE]** Cloud models default off (proposed) – confirm.
5. Each member's OS (Windows / macOS) for F3 and F4.

## Changelog
| Version | Date | Ticket | Change |
|---|---|---|---|
| 0.1 | 22 Oct 2026 | COP-xx | First draft |
