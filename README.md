# AI Copilot – STAI344 Team 4444

A private, personal desktop copilot that runs on your own laptop. It answers from your files, summarises your day from your calendar, looks things up on the web, and carries out simple actions on your computer by text or voice, always asking before anything risky.

Built for **STAI344 Software & AI Project Management** with **Ollama** (local models), **LangGraph** (agent workflow), **Pydantic AI** (typed tools and outputs) and **Streamlit** (UI).

> **Status:** Sprint 2 – research and planning. The code on `main` is the starter baseline plus an early LangGraph loop; it will be restructured to the target architecture in Sprint 3 (see [PRD §4](docs/PRD.md#4-system-architecture)).

## Planned features

| | Feature | Priority |
|---|---|---|
| F1 | Local LLM engine (Ollama) with configurable models | Mid-term |
| F2 | Ask questions about your own files (RAG with citations) | Mid-term |
| F6 | Optional cloud models: Groq and OpenRouter | Mid-term |
| F9 | Onboarding and personalization | End-term |
| F5 | Web search, page reader, weather, news | End-term |
| F3 | Computer automation: open apps, files, URLs (with confirmation) | End-term |
| F8 | Calendar (Google / Outlook) and daily morning brief | End-term |
| F4 | Voice: speak to it, hear answers | End-term |
| F7 | App interactions, e.g. play a song on Spotify | Stretch |

## Documentation

| Doc | What's in it |
|---|---|
| [docs/PRD.md](docs/PRD.md) | Product requirements, architecture, models, UI plan, roles, roadmap, risks |
| [docs/TEAM_GUIDE.md](docs/TEAM_GUIDE.md) | How we work: Jira, Git/GitHub, PR reviews, Definition of Done, standups |
| [docs/JIRA_BACKLOG.md](docs/JIRA_BACKLOG.md) | Sprint-by-sprint ticket plan |
| [docs/setup.md](docs/setup.md) | Full local setup and troubleshooting |
| [docs/research/](docs/research/) | Research spikes and decisions |

## Quick start

Needs Python 3.10+ and [Ollama](https://ollama.com/download) running. Full steps in [docs/setup.md](docs/setup.md).

```bash
ollama pull qwen2.5:7b
```

```bash
ollama pull llama3.2:3b
```

```bash
ollama pull nomic-embed-text
```

```bash
python -m venv .venv
```

```bash
pip install -r requirements.txt
```

```bash
streamlit run app/main.py
```

Run the tests:

```bash
pytest evals/ -v
```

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
