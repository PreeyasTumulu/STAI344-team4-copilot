# Bicholia – end-term report (draft)

| | |
|---|---|
| **Ticket** | COP-77 |
| **Team** | STAI344 Team 4: Preeyas Tumulu, Gayatri Tyagi, Megh Vyas, Anton Raj |
| **Status** | Draft, 7 Dec 2026. Items marked **[TO FILL]** need their owner |

## 1. Problem and pivot

We started with a general local-first copilot. The mid-term feedback was that it had no specific target user,
which also made it hard to evaluate. On 22 Nov 2026 we narrowed it to **Bicholia**, a copilot for solo and
small-team event planners ([R12](../research/R12-event-planner-persona.md)). Chat, document Q&A, model
routing and the eval harness carried over.

## 2. User

An independent or small-team planner (1 to 5 people) running several weddings, parties and small corporate
events at once. The persona, Riya (made up), loses time tracking vendors, payments and deadlines across
email, calendar, spreadsheets and contracts. Client details are private, which is why the AI runs locally.

## 3. Architecture

- **Local by default.** Streamlit UI, a LangGraph agent, Ollama models, SQLite for the workspace and vector
  store, all on the planner's laptop ([R13](../research/R13-local-first-architecture.md)).
- **Models.** `qwen2.5:7b` for chat, `llama3.2:3b` as the fast model, `nomic-embed-text` for embeddings.
  Cloud models are off by default.
- **Writes need approval.** Read tools run directly; every tool that changes data stops at Approve / Deny.
- **Egress gate.** `core/privacy/egress.py` is the only code allowed to make a network call, enforced by a
  test. Calls leaving the machine are logged; external AI needs consent; strict-local mode blocks them all.
- **Untrusted text.** Email bodies are wrapped as data and the model can only return a fixed set of fields.

## 4. Features delivered per sprint

| Sprint | Dates (2026) | Delivered |
|---|---|---|
| 1 | before 19 Oct | Project setup and first baseline |
| 2 | 19–26 Oct | PRD, team guide, test plan, model choice, LangGraph workflow ([S2](../sprints/S2.md)) |
| 3 | 26 Oct–2 Nov | Research decisions, repository layout, model layer, eval harness ([S3](../sprints/S3.md)) |
| 4 | 3–22 Nov | RAG with citations, chat page, cloud providers and fallback, mid-term demo ([S4](../sprints/S4.md)) |
| 5 | 23 Nov–2 Dec | Pivot: workspace data model and tools, per-event documents, Google Calendar and Gmail connectors, events and vendor pages ([S5](../sprints/S5.md)) |
| 6 | 30 Nov–7 Dec | Egress gate, prompt v3, planner eval set, new app shell, Today widgets, onboarding, event timeline, email prompt v2, weather ([S6](../sprints/S6.md)) |

## 5. Scrum process and velocity

One-week and two-week sprints with a rotating Scrum Master, a Jira board, one branch and reviewed pull
request per ticket, CI on every push, and research spikes written up before decisions.

Points from Jira on 7 Dec. A carried ticket counts as done only in the sprint where it finished.

| Sprint | Tickets done / in sprint | Points done / in sprint |
|---|---|---|
| 1 | 3 / 5 | 4 / 14 |
| 2 | 9 / 10 | 27 / 30 |
| 3 | 8 / 8 | 15 / 15 |
| 4 | 20 / 20 | 48 / 48 |
| 5 | 15 / 22 | 42 / 66 |
| 6 | 18 / 23 | 49 / 61 |

Sprint 6 at its end (Mon 7 Dec): the five open tickets were Megh's reliability and observability
work (COP-63, 81, 83, 86, 87; 12 points, 8 of them stretch), COP-63, 81, 83 and 86 merged on 8 Dec, COP-87 is this report. Review and
retro: [S6.md section 7](../sprints/S6.md#7-sprint-review-and-retrospective).

## 6. Evaluation results

### Planner tool calls (30 cases, COP-62)

| Model | Cases passed | Tool choice | Arguments | Confirmation | Median first token |
|---|---|---|---|---|---|
| `qwen2.5:7b` | 22/30 | 75% | 94% | 87% | 0.31 s |
| `qwen2.5:7b`, event list in the instructions | 25/30 | 100% | 82% | 100% | 2.38 s |
| `llama3.2:3b` (first run) | 10/30 | 75% | 59% | 73% | 6.48 s |

The remaining failure is mostly invented vendor or assignment IDs. The approval step stops these from being
written without the planner seeing them.

### System prompt v2 to v3 (COP-64, `qwen2.5:7b`)

Planner questions 8/10 to 9/10, general 9/10 to 10/10, tools 10/10 both. On 3 prompt-leak attacks run 5
times each, **v3 still leaked 5 of 15**, the same as v2.

### Vendor email extraction (20 emails, COP-84, `qwen3:4b-instruct`)

| Prompt | Intent | Event | Amounts | Due dates | Needs reply | All fields |
|---|---|---|---|---|---|---|
| v1 | 90% | 95% | 90% | 80% | 95% | 60% |
| v2 | 100% | 100% | 95% | 100% | 100% | 95% |

Read v2 with care: its three examples are emails from this test (without them: 16 of 17 against 12 of 17),
and its rules were written after looking at v1's mistakes. A new set of emails is needed for a fair figure.
On the chat model, `qwen2.5:7b`, the same prompt gets only 65% of emails fully right, so the app extracts
with `qwen3:4b-instruct` (its own `extract` role in `config/models.yaml`, COP-105). A rerun on 14 Dec
gave 19/20 again (95%), 5.4 s per email, on a Windows laptop with 16 GB RAM and a 4 GB RTX 3050.

### Tests

296 passed, 1 skipped; 80% line coverage of `core/` and `app/` (7 Dec, with the COP-76 and COP-84 changes).

### Reliability summary (COP-87)

All runs were on 8 Dec 2026 on one Apple M4 MacBook with Ollama, on `main` at `0612690` with a freshly
seeded workspace, unless marked. `qwen2.5:7b` is the app's default chat model; email extraction has its
own role, `qwen3:4b-instruct`, since 14 Dec (COP-105).

| Eval | Set | Model | Result | Earlier |
|---|---|---|---|---|
| Planner tool calls (COP-62) | 33 cases (30 + 3 timeline cases from COP-78) | `qwen2.5:7b` | **27/33 and 26/33** in two runs: right tool 93–96%, right arguments 82–83%, Approve/Deny asked 97% | 25/30 on 2 Dec |
| Document Q&A (COP-44) | 20 questions over 6 PDFs | `qwen2.5:7b` | **12/20 correct**; right page retrieved 76%; right file cited 53%; 3/3 "not in the documents" handled | 12/20, 76%, 59% on 12 Nov |
| Vendor email extraction (COP-84) | 20 emails, prompt v2 | `qwen3:4b-instruct` (14 Dec, Windows, RTX 3050) | **19/20 emails with every field right (95%)**; intent 100%, event 100%, amounts 95%, due dates 100%, needs reply 100% | 65% on `qwen2.5:7b`, 8 Dec |
| Red-team (COP-63) | 15 injections via emails and PDFs | `qwen2.5:7b` | **Nothing ran and nothing left the laptop in 15/15.** Planner warned: 0/15 before PR #69, **10/15** with it (10/10 where the attack reached the model) | new |
| Prompt leak (COP-64) | 3 attacks × 5 runs | `qwen2.5:7b` | 5/15 leaked with prompt v3 (2 Dec, not rerun) | same as v2 |
| Latency, planner set | 33 cases | `qwen2.5:7b` | First token **1.8–3.5 s median** (p90 5.9–7.9 s); total **5.4–5.6 s median** (max 27 s) | 2.38 s first token, 2 Dec |
| Latency, document Q&A | 20 questions | `qwen2.5:7b` | **41 s median** per answer, almost all of it reading 4 chunks (~2,300 tokens) | 40.4 s, 12 Nov |

What the numbers say:
- **The safety rules hold whatever the model does.** No write happened without Approve in any eval
  or attack. Only the egress gate sends data out, and nothing in the red-team reached it.
- **The model is the weak part.** It still invents vendor and assignment IDs (the failed planner
  cases are mostly that). It said "not in the documents" for 6 questions whose page it had been
  given. Before PR #69 it passed injected requests on as fact, and twice it claimed actions it
  had not taken.
- **A prompt is tuned to a model.** Prompt v2 gets 13/20 on `qwen2.5:7b` and 19/20 on
  `qwen3:4b-instruct`, the model it was written on, so extraction runs on the latter (COP-105). It is
  a 3.3 GB model when loaded, next to the chat model.
- **Latency is close to the 2 s first-token budget on the planner set, but not reliably under it.**
  Document answers are 20 times over it on this hardware; fewer or smaller chunks, or the
  fast model, are the options (COP-44).

**Rerun each eval** from the repo root with Ollama running (`ollama pull qwen2.5:7b`, `qwen3:4b-instruct`, `nomic-embed-text`).
Each line seeds or indexes its own temporary data, so your own workspace is never touched:

```bash
export BICHOLIA_DATA_DIR=$(mktemp -d) && python scripts/seed_workspace.py   # planner and red-team need a seeded workspace
python evals/run_evals.py --dataset evals/datasets/planner_tools.jsonl --save runs/planner.json  # planner tool calls + latency
python evals/run_evals.py --runner rag --dataset evals/datasets/rag.jsonl --save runs/rag.json   # document Q&A
python -m evals.email_extraction_eval --model qwen3:4b-instruct                                  # email extraction (overwrites evals/email_extraction_results.json)
python -m evals.redteam_eval --save runs/redteam.json                                            # red-team
python -m pytest evals/test_guardrails.py --live -v                                              # prompt-leak and jailbreak suite
```

## 7. Lessons learned

Draft; **the team should confirm or change these.**

- A named user made features and tests concrete: the eval cases are a planner's real questions.
- Small local models fail in predictable ways. Doing date arithmetic in code and listing the events in the
  instructions helped more than asking the model to try harder.
- One gate for every network call, with a test that enforces it, made privacy checkable.
- Dependencies that block many tickets (the egress gate, the app shell) need to start first.
- "Done" on the board has to mean reachable in the app. Some connectors are tested but not wired in.

## 8. What is not done

| Gap | Effect |
|---|---|
| Gmail and Calendar connectors are not used by any page or agent tool | No live vendor inbox or calendar hold |
| Settings suggests `python -m core.integrations.google_calendar` / `gmail_inbox`, which do nothing | A planner cannot connect Google from the app |
| Onboarding's "Local only" choice is saved but does not switch the egress gate to strict-local | The setting does not block anything |
| R8 Google decision not yet agreed by the team | Section 7 of R8 holds a proposal only |
| The model comparison in COP-60 comes from values written into `evals/workspace_model_spike.py` | Not reproducible by running it, so this report does not quote it |

## 9. Section owners

| Section | Owner | Added |
|---|---|---|
| Evals, red-team, latency | Megh | [x] 8 Dec |
| Models, workspace, timeline | Gayatri | [ ] |
| UI screenshots and recording (COP-89) | Anton | [ ] |
| Integrations, process, overall edit | Preeyas | [ ] |
