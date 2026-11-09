# Mid-term demo script

| | |
|---|---|
| **Ticket** | COP-39 (P-06) |
| **Length** | about 6½ minutes, plus questions |
| **When** | Sprint 4 review, Mon 10 Nov 2026 (mid-term date still **[DECIDE]**, PRD 13) |
| **Laptop** | One laptop drives everything; presenters swap at the keyboard |
| **Numbers** | [baseline-eval-report.md](baseline-eval-report.md) |

The PRD mid-term goal is an **operational baseline pipeline: chat + document Q&A + model routing, with evals in CI**. Each part below shows one piece of it.

## 1. Running order

| Time | Who | Part | What's on screen |
|---|---|---|---|
| 0:00–0:45 | Preeyas | Opening | Slide: problem, sprint goal, Sprint 4 board |
| 0:45–2:00 | Anton | Chat | Streamlit app, local model |
| 2:00–3:30 | Gayatri | Document Q&A with citations | Terminal: index two course PDFs, ask |
| 3:30–4:45 | Preeyas | Local ↔ cloud switch | Terminal: same question, cloud off then on |
| 4:45–5:45 | Megh | Eval numbers | Slide: table from the baseline report |
| 5:45–6:30 | Preeyas | What's next, questions | Slide: Sprint 5 plan |

## 2. Script

### 0:00 – Opening (Preeyas)

> We're building a local-first AI copilot: it runs on your own laptop with Ollama, answers from your own documents, and can use a cloud model only when you turn that on. Sprint 4's goal was the mid-term baseline: chat, document Q&A, and switching between local and cloud models, with metrics in every PR.

Show the board for 10 seconds and say plainly what is merged and what is still in review (see section 4).

### 0:45 – Chat (Anton)

```bash
streamlit run app/ui.py
```

1. Pick **Baseline Direct (Linear)**. Don't use the LangGraph Agent mode: it picks wrong tools on our local model (report 3.3).
2. Ask: `In two sentences: what is a Definition of Done in Scrum?`
3. Point at the line under the answer: latency and tokens in / out, measured for every answer.

> Everything you just saw ran on this laptop. No data left the machine.

If the new chat page (COP-46) is merged and tested in the dry run, use it instead and also show its error message by asking with Ollama stopped.

### 2:00 – Document Q&A with citations (Gayatri)

Index once **before** the demo so it's quick on stage (section 3). Live:

```bash
python scripts/demo_doc_qa.py data/demo_docs "What must the team deliver at the mid-term?"
```

1. Point at "unchanged 2": the files were already indexed, and change detection skipped them.
2. Read the answer and its `[2]` citation, then the source list: file name and page.
3. Second question if time allows: `What happens in a sprint retrospective?`

> PDFs are parsed, split into chunks, embedded with nomic-embed-text and stored in SQLite, all locally. The answer cites the page it came from. Next sprint this becomes a tool inside the agent and the sources show in the chat page.

### 3:30 – Local ↔ cloud switch (Preeyas)

```bash
python scripts/demo_model_switch.py
```

1. Local answers; Groq says **"Cloud models are off"**. Cloud is off by default, and nothing is sent until you turn it on.
2. Turn it on for this terminal only and run again:

   ```powershell
   $env:CLOUD_ENABLED="true"
   python scripts/demo_model_switch.py
   ```

3. Compare the two metrics lines: first token and total time. Point at the notice under the Groq answer: every cloud answer says it left the laptop.

> Same code path and same result shape for Ollama, Groq and OpenRouter. Keys live only in `.env` and never appear in logs. OpenRouter is our last-resort backup: it works but is slower, so I won't wait on it live.

**Never open `.env` on screen; it holds the API keys.**

### 4:45 – Eval numbers (Megh)

Show the table from [baseline-eval-report.md](baseline-eval-report.md#2-table-for-the-slides). Say:

- Local `llama3.2:3b` and Groq answered all 10 test questions; local first token is about 0.2 s once the model is loaded.
- The guardrail suite (prompt-leak test) passes on the real local model, and the unit tests run in CI on every push.
- **What we found:** a smaller Qwen model failed the guardrail, and agent tool calls don't work yet on either model. That's the first job next sprint.
- **What's not measured yet:** answer quality. The eval harness (COP-33) and the 20-question RAG set (COP-44) add a pass rate.

### 5:45 – What's next (Preeyas)

- Sprint 5: agent with native tool calls, document search as a tool with sources in chat, settings page with the cloud toggle, and automatic fallback to cloud.
- Questions.

## 3. Before the demo (30 minutes before)

- [ ] `ollama serve` running; `ollama list` shows `llama3.2:3b` and `nomic-embed-text`.
- [ ] `.env` has `OLLAMA_MODEL=llama3.2:3b` (not `llama3`, which is not pulled; COP-45) and `GROQ_API_KEY`. `CLOUD_ENABLED` is **not** set, so the "off" message shows.
- [ ] `pip install -r requirements.txt` done after the latest merges.
- [ ] The two course PDFs (Kickoff, Agile Sprint Lifecycles) copied into `data/demo_docs/` (`data/` is git-ignored), then indexed once: `python scripts/demo_doc_qa.py data/demo_docs "test"`.
- [ ] Model warmed up: the first local request takes about 5 s, later ones well under 1 s. Run the model-switch script once.
- [ ] Internet works (phone hotspot as backup) for the Groq part.
- [ ] Terminal font enlarged; notifications off; `.env` closed in the editor.
- [ ] Backup recording of each live part on the laptop (made in the dry run).

## 4. Fallback plan

Status on Mon 9 Nov. Update the "Status" column on demo morning.

| Part | Needs | Status 9 Nov | If merged and working | If not |
|---|---|---|---|---|
| Chat | COP-46 chat page (blocked by COP-22 → COP-35) | To Do | New chat page | Current `app/ui.py`, Baseline Direct mode (tested 9 Nov) |
| Agent with tools | COP-32, COP-34 | To Do | Short live example | Not shown live; one sentence in "What we found" |
| Document Q&A | COP-41 ingestion | In Review (PR #17) | `scripts/demo_doc_qa.py` on `main` | Run the script on a checkout of the COP-41 branch (tested 9 Nov), or play the recording |
| Citations in chat | COP-6, COP-46 | To Do | Ask in the chat page, show sources | Use `scripts/demo_doc_qa.py` (sources printed with page) |
| Cloud switch | COP-38 | **Merged** | `scripts/demo_model_switch.py` | – |
| Cloud toggle in UI | COP-48 | To Do | Toggle in settings page | `CLOUD_ENABLED` in the terminal, as scripted |
| Automatic fallback | COP-7 | To Do | Stop Ollama, ask, show the cloud notice | Mention as Sprint 5 |
| Eval pass rate | COP-33, COP-44 | To Do | Add the pass-rate row to the table | Show the baseline report; say quality isn't scored yet |

If something breaks live:

- **No internet / Groq fails:** say what it would show, play the recording, move on. Don't retry more than once.
- **Ollama stops responding:** restart `ollama serve` in a second terminal; meanwhile the next presenter talks over the slide.
- **A wrong or odd answer:** say so. It's a 3B local model, and that's why we measure. Don't rerun until it looks good.
- **Running over:** cut the second document question, then the OpenRouter mention.

## 5. Dry run

Ticket target: dry run with the whole team by 9 Nov. Fill in after it.

| | |
|---|---|
| **Date / time** | |
| **Who attended** | |
| **Total time** | |
| **Parts that failed** | |
| **Changes made** | |

Checks during the dry run:

- [ ] Each part fits its slot; total under 7 minutes.
- [ ] Each presenter runs their own commands from section 2 on the demo laptop.
- [ ] Recordings made of each live part.
- [ ] Section 4 statuses updated after the last merges.
