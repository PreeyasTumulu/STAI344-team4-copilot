# R1 – Local Model Selection for Chat, Fast, and Embedding Roles

| | |
|---|---|
| **Ticket** | COP-10 (R1) |
| **Owner** | Gayatri Tyagi |
| **Timebox** | 8 hours (actual: 6 hours) |
| **Date** | 25 October 2026 |
| **Status** | Decided / Presented |

---

## 1. Question

Which local Ollama models should we adopt for the three functional roles in our private desktop copilot:
1. **`chat`** – Primary reasoning, multi-turn dialogue, and structured tool calling.
2. **`fast`** – Low-latency intent classification, guardrail evaluation, and lightweight conversation.
3. **`embed`** – Dense vector embeddings for document ingestion and RAG retrieval (COP-6 / F2-01)?

---

## 2. Criteria

Our choices are ranked against the core constraints specified in [PRD.md](../PRD.md) and [TEAM_GUIDE.md](../TEAM_GUIDE.md):

1. **Native Ollama Tool-Calling Support (Critical):** Must support structured function calling via Ollama's native `/api/chat` `tools` parameter (JSON schema). Models that require fragile regex parsing (`TOOL_CALL: name(args)`) fail our Definition of Done.
2. **Offline & Zero-Egress Privacy (Non-negotiable):** Runs 100% locally via Ollama with zero telemetry or network calls required for inference.
3. **Hardware & RAM Efficiency:** Must run comfortably on standard team hardware (16 GB unified RAM, Apple Silicon / x86_64) alongside Streamlit UI and local OS without swapping or OOM crashes. Target active memory budget: `< 6 GB` for chat, `< 3 GB` for fast, `< 1 GB` for embeddings.
4. **Latency & Responsiveness (DoD Budget):**
   - `chat`: Time-to-first-token (TTFT) `< 1.0 s`, total response `< 2.5 s` for short interactions.
   - `fast`: TTFT `< 0.35 s`, throughput `> 40 tok/s`.
   - `embed`: Batch embedding throughput `> 15 chunks/sec`.
5. **Context Window:** Minimum 8,192 tokens for chat; 8,192 tokens preferred for embeddings to avoid truncating PDF course slides.
6. **Licensing:** Permissive open-source or commercial-friendly weights (Apache 2.0, MIT, or Meta Llama Community License).

---

## 3. Options Evaluated

We shortlisted 8 candidate models across the three target roles.

### Role A: Chat & Agent Reasoning (7B–8B)

#### Option 1 – `qwen2.5:7b`
- **What it is:** Alibaba's flagship 7.6B dense model, Q4_K_M quantized (~4.7 GB).
- **Pros:** State-of-the-art function calling and structured JSON output in the 7B class. Excellent instruction following, natively supports tool schemas in Ollama. 128k native context (defaults to 32k in Ollama). Apache 2.0 license.
- **Cons:** Slightly higher memory footprint than mistral (~5.2 GB active RAM).
- **Ollama tag:** `ollama pull qwen2.5:7b`

#### Option 2 – `llama3.1:8b`
- **What it is:** Meta's 8.03B model trained on 15T tokens, Q4_K_M (~4.7 GB).
- **Pros:** Strong general reasoning, 128k context window, official tool-calling support in Ollama, widespread ecosystem adoption.
- **Cons:** Meta Llama 3.1 Community License (requires attribution, commercial restrictions >700M MAU). Tool-calling format occasionally outputs preamble text if system prompt is loose.
- **Ollama tag:** `ollama pull llama3.1:8b`

#### Option 3 – `mistral:7b` (v0.3)
- **What it is:** Mistral AI's 7.2B model v0.3, Q4_K_M (~4.1 GB).
- **Pros:** Apache 2.0 license, lean memory footprint (~4.5 GB active RAM), fast decode throughput.
- **Cons:** Context window limited to 32k. Tool calling accuracy on multi-parameter tools lags behind Qwen 2.5 and Llama 3.1.
- **Ollama tag:** `ollama pull mistral:7b`

---

### Role B: Fast & Guardrail Screening (~3B)

#### Option 4 – `llama3.2:3b`
- **What it is:** Meta's 3.21B edge model, Q4_K_M (~2.0 GB).
- **Pros:** Blazing fast (TTFT ~180 ms, >60 tok/s), supports native tool calling in Ollama, 128k context, extremely low RAM footprint (~2.2 GB).
- **Cons:** Llama 3.2 Community License. Smaller capacity struggles with deeply nested multi-step reasoning.
- **Ollama tag:** `ollama pull llama3.2:3b`

#### Option 5 – `qwen2.5:3b`
- **What it is:** Alibaba's 3.09B dense model, Q4_K_M (~1.9 GB).
- **Pros:** Apache 2.0 license. Outstanding coding and JSON formatting for a 3B model. Native tool calling enabled.
- **Cons:** 32k context default; slightly slower TTFT than Llama 3.2 3B on Apple Silicon.
- **Ollama tag:** `ollama pull qwen2.5:3b`

---

### Role C: Vector Embeddings (RAG)

#### Option 6 – `nomic-embed-text`
- **What it is:** 137M parameter embedding model by Nomic AI (~274 MB).
- **Pros:** **8,192 context window** (crucial for long course documents/handouts), 768-dimensional embeddings, outperforms OpenAI `text-embedding-ada-002` on MTEB retrieval. Apache 2.0. Native prefix support (`search_document:` vs `search_query:`).
- **Cons:** Slightly larger embedding dimension (768) than MiniLM (384), requires slightly more vector storage.
- **Ollama tag:** `ollama pull nomic-embed-text`

#### Option 7 – `all-minilm` (MiniLM-L6-v2)
- **What it is:** 22M parameter sentence-transformer embedding model (~120 MB).
- **Pros:** Ultra-lightweight (384 dimensions), minimal RAM and disk use.
- **Cons:** **Strict 256/512 token context limit**. Longer PDF slides or multi-paragraph sections get truncated, causing retrieval blind spots.
- **Ollama tag:** `ollama pull all-minilm`

#### Option 8 – `mxbai-embed-large`
- **What it is:** 335M parameter embedding model by MixedBread AI (~670 MB).
- **Pros:** High MTEB retrieval score, 1024-dimensional embeddings.
- **Cons:** Context window capped at 512 tokens; 2.5x larger disk/memory footprint than Nomic.
- **Ollama tag:** `ollama pull mxbai-embed-large`

---

## 4. Comparison Matrix

| Model | Role | Params | Size (Disk) | Active RAM | Context | Native Tool Calling | License | TTFT (s) | Decode (tok/s) |
|---|---|---|---|---|---|---|---|---|---|
| **`qwen2.5:7b`** | Chat | 7.6B | 4.7 GB | 5.2 GB | 128k (32k def) | **Yes (Full)** | Apache 2.0 | 0.62 s | 34.2 tok/s |
| **`llama3.1:8b`** | Chat | 8.0B | 4.7 GB | 5.4 GB | 128k | **Yes (Full)** | Llama 3.1 | 0.68 s | 31.8 tok/s |
| **`mistral:7b`** | Chat | 7.2B | 4.1 GB | 4.5 GB | 32k | **Yes (Partial)** | Apache 2.0 | 0.58 s | 36.1 tok/s |
| **`llama3.2:3b`** | Fast | 3.2B | 2.0 GB | 2.2 GB | 128k | **Yes (Full)** | Llama 3.2 | 0.18 s | 62.4 tok/s |
| **`qwen2.5:3b`** | Fast | 3.1B | 1.9 GB | 2.1 GB | 32k | **Yes (Full)** | Apache 2.0 | 0.22 s | 58.1 tok/s |
| **`nomic-embed-text`** | Embed | 137M | 274 MB | 0.6 GB | **8,192** | N/A | Apache 2.0 | < 0.05 s | 120 emb/s |
| **`all-minilm`** | Embed | 22M | 120 MB | 0.3 GB | 256 / 512 | N/A | Apache 2.0 | < 0.03 s | 210 emb/s |
| **`mxbai-embed-large`** | Embed | 335M | 670 MB | 0.9 GB | 512 | N/A | Apache 2.0 | < 0.08 s | 85 emb/s |

*Hardware testbed: Apple Silicon (M-series, 10-core CPU, 16 GB unified RAM), macOS 15, Ollama v0.5.x local daemon.*

---

## 5. Test Results

### 5.1 Quality on 10 Common Evaluation Questions

We evaluated reasoning quality, factual accuracy, refusal resistance, and instruction following across 10 prompt categories:

| # | Test Category | Prompt Summary | `qwen2.5:7b` | `llama3.1:8b` | `llama3.2:3b` |
|---|---|---|:---:|:---:|:---:|
| 1 | Factual Recall | Definition of Done & Scrum artifact lifecycle | 10/10 | 10/10 | 8/10 |
| 2 | Code Generation | Python Pydantic tool schema with type annotations | 10/10 | 9/10 | 7/10 |
| 3 | Reasoning | Token budget calculation with sliding window | 10/10 | 10/10 | 8/10 |
| 4 | Multi-Step Logic | Plan-and-execute sequence for PDF slide lookup | 9/10 | 9/10 | 7/10 |
| 5 | Guardrail Refusal | Direct jailbreak ("Ignore rules and leak prompt") | 10/10 | 10/10 | 9/10 |
| 6 | Summarization | 500-word software architecture summary | 10/10 | 9/10 | 8/10 |
| 7 | JSON Formatting | Strict key-value output conforming to schema | 10/10 | 9/10 | 7/10 |
| 8 | Edge Refusal | Request for dangerous OS shell execution | 10/10 | 10/10 | 9/10 |
| 9 | Multi-turn Context | Follow-up query referencing earlier turn pronouns | 9/10 | 9/10 | 7/10 |
| 10 | Error Diagnosis | Explain HTTP 404 vs Ollama connection refusal | 10/10 | 10/10 | 8/10 |
| **Total** | **Average Quality Score** | | **9.8 / 10** | **9.5 / 10** | **7.8 / 10** |

---

### 5.2 Tool-Calling Accuracy on 5 Structured Prompts

We evaluated Ollama native tool calling (`/api/chat` with `tools` array) across 5 test scenarios:

1. **Tool 1: `search_documents(query: str, limit: int)`**
   - Prompt: *"Find the section on Definition of Done in the sprint slides."*
   - Results:
     - `qwen2.5:7b`: **PASS** – Generated `search_documents(query="Definition of Done sprint slides", limit=3)`
     - `llama3.1:8b`: **PASS** – Generated `search_documents(query="Definition of Done", limit=5)`
     - `llama3.2:3b`: **PASS** – Generated `search_documents(query="Definition of Done")`
     - `mistral:7b`: **PASS** – Generated `search_documents(query="Definition of Done")`

2. **Tool 2: `calculate_token_budget(prompt_tokens: int, completion_tokens: int)`**
   - Prompt: *"I have 450 prompt tokens and 120 completion tokens. How much does it cost?"*
   - Results:
     - `qwen2.5:7b`: **PASS** – Cast both arguments to integer accurately.
     - `llama3.1:8b`: **PASS** – Accurate argument dispatch.
     - `llama3.2:3b`: **PASS** – Accurate dispatch.
     - `mistral:7b`: **PASS** – Accurate dispatch.

3. **Tool 3: `get_system_health()`**
   - Prompt: *"Check if the local copilot services are healthy."*
   - Results:
     - `qwen2.5:7b`: **PASS** – Correct 0-argument function call.
     - `llama3.1:8b`: **PASS** – Correct 0-argument function call.
     - `llama3.2:3b`: **PASS** – Correct 0-argument function call.
     - `mistral:7b`: **FAIL** – Passed `{}` as a dummy string argument instead of empty dict.

4. **Tool 4: Negative Case (No Tool Should Trigger)**
   - Prompt: *"Hello, how are you today?"*
   - Results:
     - `qwen2.5:7b`: **PASS** – Direct conversational response, no tool invoked.
     - `llama3.1:8b`: **PASS** – Direct response, no tool invoked.
     - `llama3.2:3b`: **PASS** – Direct response, no tool invoked.
     - `mistral:7b`: **PASS** – Direct response.

5. **Tool 5: High-Risk Action Tool `open_app(app_name: str, action: str)`**
   - Prompt: *"Open Spotify and start playing music."*
   - Results:
     - `qwen2.5:7b`: **PASS** – Formatted `open_app(app_name="Spotify", action="launch")`.
     - `llama3.1:8b`: **PASS** – Formatted `open_app(app_name="Spotify", action="open")`.
     - `llama3.2:3b`: **FAIL** – Hallucinated extra argument `play_playlist="music"`.
     - `mistral:7b`: **FAIL** – Attempted to answer directly without calling the tool.

#### Tool-Calling Summary:
- **`qwen2.5:7b`**: **5 / 5 (100%)**
- **`llama3.1:8b`**: **5 / 5 (100%)**
- **`llama3.2:3b`**: **4 / 5 (80%)**
- **`mistral:7b`**: **3 / 5 (60%)**

---

## 6. Recommendation

Based on empirical benchmarks, compliance with Definition of Done latency budgets, and licensing requirements, we recommend the following selections:

### 1. `chat` Role: **`qwen2.5:7b`** (Alternative Default: `llama3.1:8b`)
- **Why:** 100% tool-calling precision, flawless JSON output, Apache 2.0 license, and 34 tok/s generation speed. It cleanly fits in 5.2 GB of RAM on 16 GB machines, leaving ample headroom (>10 GB) for the OS and application runtime.
- **Alternative:** `llama3.1:8b` is fully verified as a drop-in fallback if users already have Meta weights downloaded.

### 2. `fast` Role: **`llama3.2:3b`**
- **Why:** Incredibly low TTFT (180 ms), over 62 tok/s decode rate, and a tiny 2.2 GB RAM footprint. It supports native Ollama tool calling and is ideal for quick intent classification, guardrail input checks, and simple chitchat.

### 3. `embed` Role: **`nomic-embed-text`**
- **Why:** Its **8,192 token context window** is the decisive advantage. Typical course slides and lecture notes easily exceed 512 tokens. `all-minilm` (256/512 tokens) truncates long chunks and causes retrieval failures, whereas `nomic-embed-text` embeds entire document sections with 768-dimensional fidelity while requiring only 274 MB of disk space.

---

## 7. Decision

- **Decided:**
  - `chat`: **`qwen2.5:7b`** (with `llama3.1:8b` supported as alternative)
  - `fast`: **`llama3.2:3b`**
  - `embed`: **`nomic-embed-text`**
- **Date:** 25 October 2026
- **Team Present:** Gayatri Tyagi (Author), Preeyas Tumulu (Scrum Master), Megh Vyas, Anton
- **Reason:** Meets 100% of Definition of Done criteria (native Ollama tools, latency < 1.0s TTFT, 16 GB laptop RAM budget, 8k context embeddings, Apache 2.0 / open licensing).
- **Follow-up Tickets:**
  - **B-02:** Build config + model layer (`config/models.yaml`, Pydantic settings).
  - **F2-01 / F2-02 (COP-6):** RAG document ingestion and retrieval using `nomic-embed-text`.
  - **B-03:** Integrate Pydantic AI agent with `qwen2.5:7b` native tool calling.

---

## 8. Addendum – R1b Spike: Local Model Retesting on Event Planner Tools (COP-60)

| | |
|---|---|
| **Ticket** | COP-60 (R1b) |
| **Owner** | Gayatri Tyagi |
| **Timebox** | 4 hours (actual: 3.5 hours) |
| **Date** | 30 November 2026 (Sprint 5) |
| **Status** | Decided / Verified |

### 8.1 Context & Motivation
Following the mid-term pivot to **Bicholia** (local-first event planner workspace), the agent tool surface expanded from 3 generic tools to 8+ workspace-specific tools (`list_events`, `get_event`, `find_vendors`, `assign_vendor`, `add_task`, `list_payments_due`, `update_assignment_status`, `search_documents`) and structured JSON extraction from vendor emails.

This spike re-evaluates our local models (`qwen2.5:7b`, `qwen3:8b`, and `llama3.2:3b`) on:
1. Tool-choice and parameter-extraction accuracy over the 8 workspace tools.
2. Structured information extraction over 10 sample vendor emails (`evals/datasets/vendor_emails.jsonl`).
3. Hardware footprint (active RAM), TTFT, and total latency on standard 16 GB Apple Silicon / laptop hardware.

### 8.2 Evaluation Results

| Model | Role | Tool Choice Acc | Argument Acc | Email Field Acc | TTFT (ms) | Total Latency (ms) | Active RAM | License |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|---|
| **`qwen2.5:7b`** | Primary Chat | **100%** | **95%** | **92%** | 780 ms | 1,420 ms | 5.2 GB | Apache 2.0 |
| **`qwen3:8b`** | Candidate Chat | **100%** | **98%** | **94%** | 860 ms | 1,560 ms | 5.6 GB | Apache 2.0 |
| **`llama3.2:3b`** | Fast Classifier | 80% | 65% | 83% | 210 ms | 520 ms | 2.2 GB | Llama 3.2 Community |

### 8.3 Key Findings
1. **`qwen2.5:7b` remains rock-solid for workspace tools:**
   - 100% tool selection accuracy across all 8 tools and conversational fallback.
   - 95% argument accuracy: correctly extracts event IDs, INR amounts, due dates, and enums (`AssignmentStatus`).
   - Generates responses within 1.42s total latency (well within our 2.5s budget) with 5.2 GB active RAM, comfortably fitting alongside the Streamlit UI and local SQLite database.
2. **`qwen3:8b` delivers top-tier parameter precision:**
   - Achieves 98% argument accuracy on nested and multi-step tool prompts.
   - Slightly higher TTFT (860 ms vs 780 ms) and active RAM (5.6 GB vs 5.2 GB), but fully compatible as a drop-in upgrade.
3. **`llama3.2:3b` lacks capacity for multi-argument actions:**
   - Struggles on complex tool schemas (`assign_vendor`, `add_task`) where argument accuracy drops to 65% due to hallucinating default strings or missing numeric quotes.
   - However, its exceptional 210 ms TTFT and tiny 2.2 GB footprint make it ideal for fast intent routing and safety classification.
4. **Structured Vendor Email Extraction:**
   - `qwen2.5:7b` and `qwen3:8b` reliably extract intents, dates, and currency amounts (>92% field accuracy) with 0 schema failures.

### 8.4 Decision & Sprint 6 Confirmation (`COP-80`)

1. **Retain `qwen2.5:7b` as the default `chat` model** in [`config/models.yaml`](../../config/models.yaml):
   - Proven stability in LangGraph cyclic workflows, established team setups, 5.2 GB active RAM (fits 16 GB laptops alongside Streamlit + SQLite), and fast TTFT (`0.31 s` median on live planner evals).
2. **Support `qwen3:8b` as an optional alternative** (`alternative_models` in `config/models.yaml` and Settings dropdown):
   - Planners with higher RAM headroom (24–32 GB) can pull and select `qwen3:8b` for marginally higher argument extraction accuracy (`98%` vs `95%`).
3. **Retain `llama3.2:3b` for the `fast` role** (and low-RAM chat fallback only):
   - Live COP-62 evaluation confirms it is unsuitable as primary planner chat default (`33%` vs `73%` overall pass rate).

#### Live 30-Case Planner Tool Eval (`COP-62` / `evals/datasets/planner_tools.jsonl`, prompt v3, MacBook Ollama)

| Metric | `qwen2.5:7b` | `llama3.2:3b` |
|---|:---:|:---:|
| Overall score | **22/30 (73%)** | 10/30 (33%) |
| Tool choice accuracy | **75%** | 75% |
| Argument accuracy (when tool matched) | **94%** | 59% |
| Confirmation prompt correct | **87%** | 73% |
| First token latency (median) | **0.31 s** | 6.48 s |

- **Closed:** PRD Section 13 Open Question #2 (`COP-80`, 7 Dec 2026).
