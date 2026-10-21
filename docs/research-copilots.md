# AI Copilot Research and Proposed Skeleton Design

**Ticket:** COP-11
**Related:** COP-12 (UX research and UI mocks), COP-9 (Ollama client), COP-10 (model selection), COP-6 (RAG), COP-7 (fallbacks), COP-13 (Ollama error handling)

## 1. Purpose

Study how existing AI copilots are built (architecture, features, guardrails, speed) and use those patterns to propose a skeleton design for our copilot. This covers the technical side. The UX side is covered in COP-12.

## 2. Copilots studied

### 2.1 GitHub Copilot

- **What it is:** Coding assistant inside the IDE (inline completions, chat, agent mode).
- **Architecture:** IDE extension collects context (open files, cursor position, related files) and sends it to hosted LLMs. Different models are used for different jobs: a small fast model for inline completion and larger models for chat and agent tasks.
- **Features:** Inline suggestions, chat with workspace context, agent mode that edits files and runs commands, PR summaries.
- **Guardrails:** Content filters on prompts and responses, optional filter that blocks suggestions matching public code, admin policies for organisations.
- **Speed:** Small model for completions, streaming responses in chat, context trimming to keep prompts short.

### 2.2 Cursor

- **What it is:** AI first code editor (fork of VS Code).
- **Architecture:** Indexes the whole codebase into embeddings, retrieves relevant chunks for each question (RAG), then calls the LLM. Agent mode runs a loop of reasoning and tool calls (search, edit file, run terminal).
- **Features:** Codebase aware chat, multi file edits, agent mode, project rules files that act as a versioned system prompt.
- **Guardrails:** User approval before running terminal commands or applying edits, diff view so every change is reviewed, rules files to restrict behaviour.
- **Speed:** Pre built embedding index so retrieval is fast at question time, streaming output, choice of faster or stronger models.

### 2.3 Perplexity

- **What it is:** Answer engine (search plus LLM).
- **Architecture:** Retrieval first. The query is turned into searches, top sources are fetched and ranked, then the LLM writes an answer using only those sources.
- **Features:** Answers with inline citations, follow up questions, focus modes (academic, web, etc.).
- **Guardrails:** Grounding. Every claim is tied to a cited source, which makes hallucinations easy to spot and reduces them.
- **Speed:** Parallel retrieval, streaming the answer while sources are shown first.

### 2.4 Continue (open source)

- **What it is:** Open source copilot extension for VS Code and JetBrains.
- **Architecture:** Config file decides which model is used for each role (chat, autocomplete, embeddings). Works with local models through Ollama. Context providers (files, docs, codebase search) feed the prompt.
- **Features:** Chat, autocomplete, codebase retrieval, custom slash commands.
- **Guardrails:** Runs fully local if needed (no data leaves the machine), user controls the context that is sent.
- **Speed:** Small local model for autocomplete, separate embedding model, configurable timeouts.

**Why Continue matters most for us:** It is the closest match to our setup (local Ollama models, Python friendly, config driven). Most of its patterns can be copied directly.

## 3. Comparison

| | GitHub Copilot | Cursor | Perplexity | Continue |
|---|---|---|---|---|
| Model hosting | Cloud | Cloud | Cloud | Cloud or local (Ollama) |
| Retrieval (RAG) | Workspace context | Embedding index of codebase | Live web search | Context providers + embeddings |
| Agent loop with tools | Yes (agent mode) | Yes | Limited | Yes |
| Tool call format | Structured function calling | Structured function calling | Internal | Structured function calling |
| Citations or sources | Partial | File references | Yes, always | File references |
| Human approval for actions | Yes | Yes | Not needed | Yes |
| Streaming | Yes | Yes | Yes | Yes |
| Separate small and large models | Yes | Yes | Yes | Yes (per role) |
| Config driven prompts and models | Partly | Rules files | No | Yes (config file) |

## 4. Common patterns across all four

1. **Retrieve before generating.** Every copilot grounds the answer in context (files, docs, web) instead of relying only on the model.
2. **Structured tool calling.** Tools are called through a JSON schema (function calling), not by parsing free text.
3. **One agent loop with a step limit.** Reason, call tool, observe, repeat, with a hard limit on steps.
4. **Right model for the job.** Small fast model for simple tasks, larger model for reasoning, separate embedding model for retrieval.
5. **Streaming.** Users see tokens as they come, which makes the app feel faster even when total time is the same.
6. **Fail clearly.** Timeouts, retries and clear error messages instead of hanging or returning empty answers.
7. **Configuration outside code.** Prompts, model names and limits live in config files and are versioned.
8. **Measure everything.** Latency and token usage are tracked per request.

## 5. Gaps in our current code (main, commit 88d5913)

| Pattern | Current state | Gap |
|---|---|---|
| Retrieve before generating | `search_knowledge_base` uses 5 hard coded sentences | No real documents or embeddings (COP-6) |
| Structured tool calling | Regex parses `TOOL_CALL: name(args)` from text | Fragile with small 3B models |
| Agent loop | Manual `while` loop in `CopilotGraph.run()`; `compile_langgraph()` is not used | Not using LangGraph at runtime |
| Fail clearly | No `timeout` on `requests.post`; HTTP errors not caught; agent ignores error dict | Hangs, raw 404s, empty answers (COP-13, COP-7) |
| Rate limiting | New client created on every button click | 5 calls/min limit never enforced across requests |
| Measure everything | Tokens estimated as words x 1.3 | Ollama already returns real counts |
| Configuration | Prompts are in YAML (good); model name hard coded as `llama3` | Model and limits should be in config (COP-10) |
| Health check | `get_system_health` always returns `ONLINE` | Not a real check |

## 6. Proposed skeleton design

### 6.1 Request flow

```
User (Streamlit UI)
   |
   v
Input guard  ---- blocked ----> polite refusal
   |
   v
LangGraph (compiled StateGraph)
   |
   +--> agent node --(tool call)--> tools node --+
   |        ^                                    |
   |        +------------- observation ----------+
   |
   +--> (final answer or step limit reached)
   |
   v
Output guard (grounded? leaks system prompt?)
   |
   v
Answer + sources + latency + real token counts
```

### 6.2 Components

| Layer | Responsibility | Notes |
|---|---|---|
| **UI** (`app/ui.py`) | Chat input, streamed answer, sources, metrics, trace expander | Keep one client and one compiled graph in `st.session_state` or `st.cache_resource` |
| **Orchestration** (`core/graph.py`) | Compiled LangGraph StateGraph: `agent`, `tools`, `guard` nodes, step limit | Use `compile_langgraph()` as the runtime, not the manual loop |
| **LLM client** (`core/llm_client.py`) | Single wrapper around Ollama | `timeout`, catch connection, HTTP and timeout errors, always return the same result shape, real token counts from `prompt_eval_count` and `eval_count` |
| **Tools** (`core/tools.py`) | Knowledge base search, health check, token budget | Define tools as JSON schemas and use Ollama native tool calling through `/api/chat` |
| **Retrieval** (`core/retriever.py`) | Chunk docs, embed, search top k with source metadata | Can use a local embedding model such as `all-minilm` through Ollama (COP-6) |
| **Guardrails** (`core/guards.py`) | Input check (jailbreak patterns), output check (prompt leakage, answer must cite a source) | Builds on `evals/test_guardrails.py` |
| **Config** (`config/settings.yaml`) | Model names, timeouts, rate limit, max steps, prompt version | Model choice comes from COP-10 |
| **Prompts** (`prompts/`) | Versioned YAML prompts | Already in place |
| **Evals** (`evals/`) | Unit tests with mock client, guardrail tests, error handling tests | Add tests for COP-13 cases |

### 6.3 Proposed folder structure

```
app/
  ui.py
core/
  llm_client.py      # Ollama wrapper (replaces wrapper.py)
  graph.py           # compiled LangGraph
  state.py
  tools.py
  retriever.py       # new, COP-6
  guards.py          # new
config/
  settings.yaml      # new
prompts/
  v1_system.yaml
  agent_v1.yaml
docs/
  research-copilots.md
evals/
  test_agent_graph.py
  test_guardrails.py
  test_llm_client.py # new, COP-13
```

### 6.4 Standard result shape from the LLM client

Every call returns the same structure, success or failure, so the graph and UI never have to guess:

```python
{
    "ok": True,                  # False on any error
    "text": "...",               # empty string on error
    "error": None,               # short readable message on error
    "metrics": {
        "latency_ms": 0.0,
        "prompt_tokens": 0,      # from Ollama prompt_eval_count
        "completion_tokens": 0,  # from Ollama eval_count
        "model": "llama3.1:8b"
    }
}
```

## 7. Impact on model selection (input for COP-10)

- Native tool calling in Ollama only works with models that support tools. The original `llama3` does not. Models such as `llama3.1`, `qwen2.5` and `mistral` do.
- Suggest shortlisting at least one small (around 3B) and one medium (around 8B) model that both support tool calling.
- A separate small embedding model is needed for retrieval (COP-6).

## 8. How this maps to existing tickets

| Ticket | What this research suggests |
|---|---|
| COP-6 RAG | Real document chunks, local embeddings, return source metadata with every chunk |
| COP-7 Fallbacks | Standard result shape, timeouts, readable errors, retry once on timeout |
| COP-9 Ollama client | Build `llm_client.py` with config, timeout, real token counts |
| COP-10 Models | Pick models that support tool calling, plus one embedding model |
| COP-12 UX | Streamed answers, visible sources, trace expander for tool steps |
| COP-13 Bug | Fix error handling in the client and in `agent_node` |

## 9. Open questions for the team

1. Do we move from regex tool parsing to Ollama native tool calling this sprint or next?
2. Which documents go into the knowledge base for RAG (course material, project docs, or both)?
3. Should every answer be required to show at least one source?
4. Do we switch the runtime to the compiled LangGraph graph now, before COP-6 and COP-7 add more nodes?

## 10. References

- GitHub Copilot documentation: https://docs.github.com/en/copilot
- Cursor documentation: https://docs.cursor.com
- Perplexity: https://www.perplexity.ai
- Continue documentation: https://docs.continue.dev
- Ollama API (generate, chat, tool calling, token counts): https://github.com/ollama/ollama/blob/main/docs/api.md
- LangGraph documentation: https://langchain-ai.github.io/langgraph/
