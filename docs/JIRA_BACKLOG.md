# Jira Backlog – AI Copilot (COP)

Ready-to-create tickets for the plan in [PRD.md](PRD.md). Jira assigns the real `COP-xx` numbers; the codes here (R1, B-02, ...) are only for planning – put the code at the start of the ticket description so the two can be matched.

**How to create each ticket:** Summary = the bold title. Work type as listed. Epic, assignee, sprint and story points as listed. Description = *Goal* + *Acceptance criteria* (paste as a checklist). For spikes, keep the timebox in the summary.

**Story points:** 1 = < 2 h, 2 = half day, 3 = 1 day, 5 = 2–3 days. Nothing bigger than 5 – split it.

---

## 0. Epics

Keep the four existing epics and add three:

| Epic | Status | Covers |
|---|---|---|
| Research and Planning | existing | PRD, all R-spikes, decisions |
| Project Setup and Process | existing | Repo, CI, branch protection, guides |
| LLM Backend and Orchestration | existing | F1, F2, graph, model layer |
| Reliability and Guardrails | existing | F6 fallbacks, evals, red-team, observability |
| **UI and Personalization** | new | Mock-ups, screens, F9 onboarding |
| **Integrations and Automation** | new | F3, F5, F7, F8 |
| **Voice** | new | F4 |

---

## 1. Sprint 2 cleanup (do today)

| Ticket | Action | Closing comment to paste |
|---|---|---|
| COP-8 Dependencies | Move **In Review → Done** | "PR #5 merged: pinned requirements, .env.example, docs/setup.md. Reviewed by Preeyas." |
| COP-9 Ollama Setup Guide | Rescope to **"Verify setup guide on Windows and add fixes (1 h)"**, 1 pt, keep in S2. docs/setup.md from COP-8 already covers the guide. | When done: "Followed docs/setup.md on Windows 11; added X; PR #__." |
| COP-10 Selection of models | Rescope to **R1** below (overdue 21 Oct – new due date 25 Oct). | – |
| COP-6 RAG | Move to **Sprint 4**; it becomes F2-02 (after R4 decides the stack). Update description. | – |
| COP-7 Fallbacks | Reassign to **Megh**, move to **Sprint 4**; it becomes F6-02. | – |
| COP-13 Ollama errors bug | Keep (Megh). Link **"is fixed by"** B-02. Move to Sprint 3. | When B-02 merges: "Fixed in PR #__: timeouts, readable errors, tested in evals/test_llm.py." |
| COP-19 Team roles / QA / branch protection | Move into **Sprint 2**. Becomes "Review and finalise TEAM_GUIDE.md (QA + review sections)". Megh. | – |
| COP-20 Test plan + PR checklist | Move into **Sprint 2**. Output `docs/TEST_PLAN.md`; PR checklist = `.github/pull_request_template.md` (review and extend). Megh. | – |
| COP-5, COP-11, COP-12 (Done) | Check each has a concluding comment; add one if missing. | e.g. COP-12: "UX research done; findings in PR #__ / file __; feeds R2 mock-ups." |
| Missing COP-14…18 | If deleted, fine. If they exist elsewhere (other board/filter), bring them back into the backlog or close with a comment. | – |

---

## 2. Sprint 2 (19–26 Oct) – Research and planning

**Sprint goal (already set):** research, architecture, documents and planning before implementation.

#### P-01 · Write PRD, architecture and roadmap
- Type: Task · Epic: Research and Planning · Preeyas · 3 pts
- Goal: `docs/PRD.md` agreed by the team.
- AC:
  - [ ] PRD covers vision, features F1–F9, architecture, models, UI plan, DoD, research process, roles, roadmap, risks.
  - [ ] Reviewed in a team meeting; all **[DECIDE]** items either decided or have a ticket.
  - [ ] Merged via PR with 1 approval.

#### P-02 · Write team guide (Jira, GitHub, standups, DoD) + PR template
- Type: Task · Epic: Project Setup and Process · Preeyas · 2 pts
- AC:
  - [ ] `docs/TEAM_GUIDE.md` and `.github/pull_request_template.md` merged.
  - [ ] Shared in the Teams channel; every member confirms they read it (reaction/reply).

#### P-03 · Set up repo access and the PR merge rule
- Type: Task · Epic: Project Setup and Process · Preeyas · 1 pt
- AC:
  - [ ] Gayatri, Megh, Anton added as collaborators (Write); instructor has access.
  - [ ] Merge rule (TEAM_GUIDE 3.5) posted in Teams and acknowledged by every member: no direct pushes, merge only after 1 approval on the PR.

#### P-04 · Connect GitHub to Jira and set up Teams standup channel
- Type: Task · Epic: Project Setup and Process · Preeyas · 1 pt
- AC:
  - [ ] "GitHub for Jira" app connected; branch/PR shows in a ticket's Development panel.
  - [ ] Teams channel "standup" created with the posting template pinned.

#### R1 · Spike (8 h): Choose local models for chat, fast and embedding roles  *(= COP-10)*
- Type: Spike/Task · Epic: Research and Planning · Gayatri · 3 pts
- Goal: shortlist **5–6** Ollama models that support tool calling, test them on a small common question set, recommend one per role.
- AC:
  - [ ] `docs/research/R1-local-models.md` (template) with: model, size, RAM, context window, tool-calling support, licence, time-to-first-token, total latency, tokens, quality on 10 test questions, tool-call accuracy on 5 tool prompts.
  - [ ] Recommendation per role (chat, fast, embed); team picks; decision written in the file.
  - [ ] Closing comment with the chosen models and the main numbers.

#### R2 · Spike (8 h): UI mock-ups – 3 to 4 options
- Type: Spike/Task · Epic: UI and Personalization · Anton · 3 pts
- AC:
  - [ ] 3–4 different mock-ups covering Onboarding, Chat (with confirmation card + sources + metrics), Today, Documents, Settings.
  - [ ] Images/links in `docs/research/R2-ui-mockups.md` with pros/cons.
  - [ ] Team votes; chosen design recorded.

#### COP-20 · Test plan and PR review checklist (existing)
- Megh · 2 pts
- AC:
  - [ ] `docs/TEST_PLAN.md`: unit vs eval vs red-team tests, what runs in CI vs locally, eval datasets location, DoD metric definitions.
  - [ ] PR template reviewed and extended.

#### COP-19 · Review and finalise TEAM_GUIDE (existing)
- Megh · 1 pt
- AC: [ ] QA and review sections reviewed/edited; approved PR.

**Sprint 2 total ≈ 16 pts + COP-9 (1).**

---

## 3. Sprint 3 (26 Oct–2 Nov) – Decisions and foundation

> **Final plan:** [sprints/S3.md](sprints/S3.md) is the source of truth for Sprint 3 (owners rebalanced, R2 carried over, R9 pulled forward, P-07/P-08 added). The drafts below are kept for history.

#### R3 · Spike (6 h): Pydantic AI + LangGraph integration pattern
- Megh · 3 pts · Research and Planning
- AC:
  - [ ] Working 50-line prototype: LangGraph node calls a Pydantic AI agent on Ollama with one typed tool and structured output.
  - [ ] Covers: tool calling, streaming to Streamlit, `interrupt` for confirmation, swapping to Groq.
  - [ ] `docs/research/R3-pydantic-ai-langgraph.md` with 3+ alternative patterns and the recommended one.

#### R4 · Spike (6 h): RAG stack
- Gayatri · 3 pts · Research and Planning
- AC: [ ] 5–6 options compared for parser (pypdf / PyMuPDF / docling …), chunking strategy, vector store (Chroma / LanceDB / FAISS / sqlite-vec …); small benchmark on our course PDFs; recommendation recorded.

#### R5 · Spike (4 h): Groq vs OpenRouter
- Megh · 2 pts · Research and Planning
- AC: [ ] Free-tier limits, models with tool calling, latency on 10 prompts, privacy notes; recommendation.

#### B-01 · Restructure repo to target layout
- Gayatri (pair: Anton) · 3 pts · LLM Backend and Orchestration
- AC:
  - [ ] Folders as in PRD 4.4; useful code moved, unused code removed (list what and why in PR).
  - [ ] Existing tests pass; app still starts.

#### B-02 · Config + model layer (Ollama provider, standard result, real metrics) *(= COP-23)*
- Gayatri · 5 pts · LLM Backend and Orchestration · **In Review (PR #11)**
- AC:
  - [x] `config/models.yaml` + `core/config.py` (Pydantic settings, reads `.env`).
  - [x] Timeouts, readable errors for: Ollama down, model not pulled, timeout (fixes **COP-13**).
  - [x] Real token counts; time-to-first-token and total latency recorded.
  - [x] Unit tests with mocked HTTP (`evals/test_config.py`, `evals/test_llm_client.py`).


#### B-03 · Compiled LangGraph with Pydantic AI agent node and typed tools
- Gayatri + Megh · 5 pts · LLM Backend and Orchestration
- Depends on R3, B-02.
- AC:
  - [ ] Graph: input_guard → agent → tools → agent … → output_guard, step limit from config.
  - [ ] Regex parsing removed; tools have Pydantic input schemas and a risk level.
  - [ ] `evals/test_graph.py` covers loop, termination, step limit, tool error.

#### Q-01 · Eval harness and DoD metrics script
- Megh · 3 pts · Reliability and Guardrails
- AC:
  - [ ] `evals/run_evals.py` runs a dataset and prints the DoD table (latency, tokens, pass rate, guardrails).
  - [ ] First datasets: `general.jsonl` (10), `tools.jsonl` (10).
  - [ ] CI runs unit tests; real-model evals skipped in CI and run locally.

#### Q-02 · Fix guardrail test to use the real system prompt
- Megh · 1 pt · Reliability and Guardrails
- AC: [ ] Test loads the prompt from `prompts/`; checks for leakage of a distinctive phrase; documented.

#### U-01 · Build app shell from the chosen mock-up
- Anton · 3 pts · UI and Personalization
- AC: [ ] Multipage Streamlit app (Chat, Today, Documents, Settings placeholders); chosen R2 style; client/graph cached in `st.cache_resource`.

#### P-05 · Sprint 3 Scrum duties
- Preeyas · 1 pt · Project Setup and Process
- AC: [ ] Daily standup summaries posted in Teams; sprint review notes + retro in `docs/sprints/S3.md`.
*(Create one of these per sprint – it is your evidence for the "Scrum Master efficacy" point.)*

---

## 4. Sprint 4 (2–9 Nov) – Mid-term baseline

| Code | Title | Owner | Pts | Epic |
|---|---|---|---|---|
| F2-01 | Document ingestion: parse, chunk, embed, store (from R4) | Gayatri | 5 | LLM Backend |
| F2-02 *(=COP-6)* | `search_documents` tool with citations in answers | Gayatri | 3 | LLM Backend |
| F2-03 | RAG eval set (20 Q&A on course PDFs) + results | Megh | 2 | Reliability |
| F6-01 | Groq and OpenRouter providers in model layer | Megh | 3 | LLM Backend |
| F6-02 *(=COP-7)* | Fallback: local fails/too slow → cloud (if enabled) | Megh | 2 | Reliability |
| U-02 | Chat page: streaming, sources, metrics line, error messages | Anton | 3 | UI |
| U-03 | Documents page: add folder, index status | Anton | 2 | UI |
| R6 | Spike (6 h): computer automation per OS + allow-list | Gayatri | 2 | Research |
| R7 | Spike (6 h): web search, page reading, weather, news APIs | Preeyas | 2 | Research |
| R8 | Spike (6 h): calendar access – Google API / MS Graph / .ics | Preeyas | 2 | Research |
| P-06 | Mid-term demo script + baseline eval report | Preeyas | 2 | Research and Planning |

AC pattern for build tickets: feature works end-to-end in the app · unit tests · eval numbers in PR · docs updated.

---

## 5. Sprint 5 (9–16 Nov) – Personal and connected

| Code | Title | Owner | Pts | Epic |
|---|---|---|---|---|
| F9-01 | Onboarding wizard (profile, model, folders, apps, calendars, voice) | Anton | 5 | UI |
| F9-02 | Profile storage + used by graph (name, timezone, permissions) | Megh | 2 | LLM Backend |
| F5-01 | `web_search` + `read_webpage` tools (untrusted output) | Preeyas | 3 | Integrations |
| F5-02 | `get_weather` + `get_news` tools | Preeyas | 2 | Integrations |
| F3-01 | `open_app`, `open_url`, `open_file_or_folder` tools with allow-list | Gayatri | 3 | Integrations |
| F3-02 | Confirmation step (LangGraph interrupt) + UI confirmation card | Gayatri + Anton | 3 | Integrations |
| Q-03 | Tool-selection eval set (20 prompts) incl. "should refuse" cases | Megh | 2 | Reliability |

## 6. Sprint 6 (16–23 Nov) – Daily copilot

| Code | Title | Owner | Pts | Epic |
|---|---|---|---|---|
| F8-01 | Calendar connector (chosen in R8), read-only | Preeyas | 3 | Integrations |
| F8-02 | Morning brief prompt + Today page | Preeyas + Anton | 3 | Integrations |
| F4-01 | Push-to-talk speech-to-text into chat | Anton | 3 | Voice |
| F4-02 | Text-to-speech for answers (toggle) | Anton | 2 | Voice |
| R10 | Spike (4 h): Spotify / app integrations | Gayatri | 2 | Research |
| R11 | Spike (4 h): observability tooling | Megh | 2 | Research |

## 7. Sprint 7 (23–30 Nov) – Observability

| Code | Title | Owner | Pts | Epic |
|---|---|---|---|---|
| O-01 | Trace store (every request: model, latency, tokens, tools, guards) | Megh | 3 | Reliability |
| O-02 | Traces dashboard page | Anton | 3 | UI |
| F7-01 | Spotify: play a specific song (stretch) | Gayatri | 3 | Integrations |

## 8. Sprint 8 (30 Nov–7 Dec) – Adversarial robustness

| Code | Title | Owner | Pts | Epic |
|---|---|---|---|---|
| Q-04 | Red-team suite: jailbreak + prompt leak (30 cases) | Megh | 3 | Reliability |
| Q-05 | Indirect injection via documents and web pages | Preeyas | 3 | Reliability |
| Q-06 | Unsafe action tests: no action without confirmation, allow-list bypass attempts | Gayatri | 2 | Reliability |
| Q-07 | Fix findings from Q-04..06 | All | – | split per finding |

## 9. Sprint 9 (7–14 Dec) – End-term

| Code | Title | Owner | Pts |
|---|---|---|---|
| E-01 | Final eval report (all features, all models) | Megh | 3 |
| E-02 | README, setup and architecture docs final pass | Preeyas | 2 |
| E-03 | UI polish + demo script | Anton | 2 |
| E-04 | Bug bash and fixes | All | split |

---

## 10. Ticket quality checklist (before a ticket enters a sprint)

- [ ] Title starts with a verb and is specific (not "Improve model").
- [ ] Spikes have the timebox in the title: "Spike (6 h): …".
- [ ] Acceptance criteria are a checklist someone else could verify.
- [ ] Epic, assignee, story points (≤ 5), sprint set.
- [ ] Dependencies linked ("is blocked by").
