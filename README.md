# Bicholia – STAI344 Team 4444

**Bicholia** is a private assistant for **solo and small-team event planners** that runs on their own laptop. It keeps every event, vendor, payment and contract in one local workspace, connects to Google Calendar and Gmail, and answers or acts when asked by text, on the laptop or from a phone. Client data never goes to an external AI model unless the planner says yes.

Built for **STAI344 Software & AI Project Management** with **Ollama** (local models), **LangGraph** (agent workflow), **Pydantic AI** (typed tools and outputs) and **Streamlit** (UI, redesigned for Bicholia in Sprint 5).

> **Status:** Sprint 5 (23 Nov – 7 Dec 2026), the Bicholia pivot after the mid-term feedback. See [PRD v0.2](docs/PRD.md) and [Sprint 5](docs/sprints/S5.md). The code on `main` is the mid-term baseline (chat, RAG, cloud switch) plus the planner workspace data model (COP-57, `python scripts/seed_workspace.py` loads demo data); the tools, integrations and new UI are being built this sprint.

## Features

| | Feature | Status |
|---|---|---|
| F1 | Local LLM engine (Ollama) with configurable models | Done (mid-term) |
| F2 | Questions over your files with citations, now per event | Done → per-event in S5 |
| F6 | Optional cloud models (Groq, OpenRouter), off by default, behind the privacy prompt | Done → gated in S5 |
| W1–W2 | Event workspace: events, vendors, assignments, tasks, payments, and event-scoped tools | S5 |
| F8 | Google Calendar sync and holds | S5 |
| F10 | Gmail vendor inbox (read-only, local triage) | S5 |
| X3 | Egress gate: privacy prompt and audit log for every outbound call | S5 |
| U1–U3 | Streamlit redesign: themes, Today widgets, events board, vendor directory | S5 |
| M1 | Phone access through the laptop (Tailscale serve, passcode; [guide](docs/phone-access.md)) | S5, S6 |
| F9 | Onboarding and customisation | End-term |

## Documentation

| Doc | What's in it |
|---|---|
| [docs/PRD.md](docs/PRD.md) | Product requirements, architecture, models, UI plan, roles, roadmap, risks |
| [docs/TEAM_GUIDE.md](docs/TEAM_GUIDE.md) | How we work: Jira, Git/GitHub, PR reviews, Definition of Done, standups |
| [docs/JIRA_BACKLOG.md](docs/JIRA_BACKLOG.md) | Sprint-by-sprint ticket plan |
| [docs/setup.md](docs/setup.md) | Full local setup and troubleshooting |
| [docs/research/](docs/research/) | Research spikes and decisions (R12 persona, R13 local-first architecture, R14 Streamlit redesign) |
| [docs/mockups/](docs/mockups/) | Bicholia frontend mock-ups for the team vote |
| [docs/sprints/](docs/sprints/) | Sprint plans, standups and retros |

## Quick start

Needs Python 3.10+ (3.11 recommended) and [Ollama](https://ollama.com/download) running. One command pulls the models, installs everything and loads the demo workspace (made-up people and events). Full steps in [docs/setup.md](docs/setup.md).

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
```

macOS or Linux:

```bash
sh scripts/setup.sh
```

Then run the command it prints, which is `BICHOLIA_DATA_DIR=data/demo .venv/bin/streamlit run app/main.py` (on Windows `$env:BICHOLIA_DATA_DIR="data\demo"; .venv\Scripts\streamlit run app\main.py`).

For development, `scripts/dev_setup.ps1` / `dev_setup.sh` also run the unit tests, and `pytest evals/ -v` runs them again later.

## Current project structure

```
app/main.py            Streamlit entry point (multipage shell)
app/pages/             Chat, Today, Documents, Settings pages
app/components/        Shared UI helpers (cached client/graph, sidebar)
core/graph/            LangGraph agent loop and agent state
core/llm/              Ollama client, cloud providers, result schema
core/rag/              Document parse, chunk, embed, SQLite vector store
core/tools/            Tool registry
prompts/               Versioned system prompts (YAML)
evals/                 Unit, agent and guardrail tests
docs/                  PRD, team guide, setup, research
.github/workflows/     CI (runs pytest on every PR)
```

## Team

| Member | Role |
|---|---|
| Preeyas Tumulu | Scrum Master, backend (web tools, calendar) |
| Gayatri Tyagi | LLM backend and orchestration |
| Megh Vyas | Reliability, guardrails and QA |
| Anton | UI and integration |

## Contributing

Every change needs a Jira ticket (`COP-xx`), a branch `COP-xx-short-name`, and a PR titled `COP-xx: ...` with one approving review before merging. Never push directly to `main`. See [docs/TEAM_GUIDE.md](docs/TEAM_GUIDE.md).
