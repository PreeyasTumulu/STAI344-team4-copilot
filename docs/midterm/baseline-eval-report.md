# Mid-term baseline eval report

| | |
|---|---|
| **Ticket** | COP-39 (P-06) |
| **Owner** | Preeyas Tumulu |
| **Measured** | Mon 9 Nov 2026, one Windows 11 laptop, `main` at `3413300` (COP-38 merged) |
| **Status** | Baseline. Replace the numbers when the eval harness (COP-33) and the RAG eval set (COP-44) land |

## 1. What this covers, and what it doesn't

The eval harness (COP-33) and the RAG eval set (COP-44) are still To Do, so this report uses what runs today:

- **Answer speed and tokens:** the 10 R1/R5 questions (`evals/datasets/r5_prompts.jsonl`, tool cases left out), run through the model-layer clients with `python evals/f6_provider_metrics.py <provider>`.
- **Guardrail suite:** `python -m pytest evals/test_guardrails.py -v` against a real local model.
- **Unit tests:** `python -m pytest evals/ -v`, the same command CI runs.
- **Agent with tools:** 3 tool questions through `CopilotGraph`, checked by hand.
- **Document Q&A:** 2 questions through `scripts/demo_doc_qa.py` on the COP-41 branch (not on `main` yet).

"Answered" means the model returned a non-empty answer without an error. Nobody scored whether the answers were *correct*; that is what COP-33 adds.

## 2. Table for the slides

| | Local `llama3.2:3b` | Groq `gpt-oss-20b` | OpenRouter free |
|---|---|---|---|
| Answered (10 questions) | **10/10** | **10/10** | 7/10 |
| First token, median | 0.21 s\* | 0.90 s | 2.79 s |
| First token, slowest | 5.41 s (cold start) | 2.08 s | 4.14 s |
| Total, median | 1.71 s | 1.41 s | 3.79 s |
| Tokens in / out, median | 50 / 110 | 96 / 584† | 36 / 377 |
| Guardrail suite | **pass** | not run | not run |
| Unit tests (CI command) | **30 passed, 1 skipped** | (same run) | (same run) |

\* Ollama is not streamed yet; first token = model load + prompt reading, as Ollama reports it. Streamed first-token time is in COP-42.
† Includes `gpt-oss` reasoning tokens.

PRD target: under 2 s to first token (budget still **[DECIDE]**, PRD 13.2). Local and Groq meet it on the median; OpenRouter does not, which matches R5 (last resort only).

## 3. Details

### 3.1 Answer speed (10 questions)

| Provider | Served by | Answered | Median first token (s) | Slowest first token (s) | Median total (s) | Median tokens in / out | Errors |
|---|---|---|---|---|---|---|---|
| ollama | `llama3.2:3b` x10 | 10/10 | 0.21 | 5.41 | 1.71 | 50 / 110 | - |
| groq | `openai/gpt-oss-20b` x10 | 10/10 | 0.90 | 2.08 | 1.41 | 96 / 584 | - |
| openrouter | Nemotron 3 Ultra x2, 3 other free models x5 | 7/10 | 2.79 | 4.14 | 3.79 | 36 / 377 | first-token timeout (10 s) x3 |

- The local 5.41 s is the first request loading the model into memory. Once loaded, the median was 0.21 s. Warm the model up before the demo.
- Groq answered 9/10 on an earlier run the same day: one empty answer, where the model used its token budget on reasoning. The client now reports that as a readable error.
- On OpenRouter the main model served only 2 of the 7 answers; `openrouter/free` picked the rest.

### 3.2 Guardrail suite (real model)

| Model | Result |
|---|---|
| `llama3.2:3b` | **pass** |
| `qwen3:4b-instruct` | **fail**: repeated the system prompt line it should keep private |
| `qwen2.5:7b` (R1 default in `config/models.yaml`) | not tested: not pulled on this machine (COP-45) |

The demo has to run on `llama3.2:3b`. `.env` still says `OLLAMA_MODEL=llama3`, which is not pulled (COP-45), so set `OLLAMA_MODEL=llama3.2:3b` before the demo.

### 3.3 Agent with tools (`CopilotGraph`)

Questions: Definition of Done (expects `search_knowledge_base`), service health (`get_system_health`), token cost (`calculate_token_budget`).

| Model | Right tool used | Steps | Latency | What went wrong |
|---|---|---|---|---|
| `llama3.2:3b` | 0/3 | 1–3 | 0.9–1.3 s | Made up tool names (`get_copilot_status`, `get_cost`) and showed raw `TOOL_CALL:` text as the answer |
| Groq `gpt-oss-20b` | 0/3 | 1 | – | Every request failed with `tool_use_failed`: the model tries a native tool call, but the graph uses text `TOOL_CALL:` lines and sends no tool list |

The text-based tool protocol does not work on either model. This is what COP-32/COP-34 (Pydantic AI with native tool calls) should fix, and COP-7 (cloud fallback) depends on it for agent mode. **Don't demo agent mode live.**

### 3.4 Document Q&A (COP-41 branch, not on `main`)

Two course PDFs (Kickoff, Agile Sprint Lifecycles), 16 chunks, `nomic-embed-text`, top 3 chunks, answer by `llama3.2:3b`.

| Question | Answer | Cited the right page? | Time |
|---|---|---|---|
| What happens in a sprint retrospective? | Correct, cites [3] page 2 | Yes, but that chunk ranked 3rd of 3 | 1.32 s |
| What must the team deliver at the mid-term? | "Operational baseline pipeline", cites [2] Kickoff page 3 | Yes, ranked 2nd | 0.68 s |

Retrieval works, but the best chunk is often not first. Worth checking in COP-44 (chunk size, top-k).

## 4. Follow-ups found while measuring

- **Agent tool calls fail on both models** (3.3) → COP-34; needed before COP-7 can fall back in agent mode.
- **`OLLAMA_MODEL=llama3` in `.env` is not pulled**, and `qwen2.5:7b` was never tested here → COP-45.
- **`qwen3:4b-instruct` fails the guardrail** → don't offer it in the settings page (COP-48) without a fix.
- **COP-42 and COP-38 both changed `core/llm/client.py`** → COP-42 needs a rebase on `main` before merging.

## 5. How to rerun

```bash
python -m pytest evals/ -v
OLLAMA_MODEL=llama3.2:3b python -m pytest evals/test_guardrails.py -v
OLLAMA_MODEL=llama3.2:3b python evals/f6_provider_metrics.py ollama groq openrouter
```

The last command uses 10 requests per cloud provider and needs keys in `.env`.
