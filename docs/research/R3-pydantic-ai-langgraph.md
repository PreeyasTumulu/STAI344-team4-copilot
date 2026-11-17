# R3 – Pydantic AI + LangGraph integration pattern

| | |
|---|---|
| **Ticket** | COP-32 (R3) |
| **Owner** | Megh Vyas · Reviewer: Preeyas Tumulu |
| **Timebox** | 6 hours (actual: 6 hours) |
| **Date** | 13 November 2026 |
| **Status** | Tested; waiting for the team decision |

## 1. Question

How should the copilot's agent node use Pydantic AI inside LangGraph so that tool calls are typed and native (no `TOOL_CALL:` regex), the loop has a step limit, risky actions wait for the user's confirmation, answers can stream to Streamlit, and the same graph can switch from Ollama to Groq?

## 2. Criteria

In order of importance:

1. **Tool calls work on our local models** (`qwen2.5:7b`, `llama3.2:3b`), measured on `evals/datasets/tools.jsonl`.
2. **The graph stays in control:** visible nodes (`input_guard → agent → tools → agent … → output_guard`, PRD 4.2), step limit from config, one place to run tools and catch their errors.
3. **Confirmation before ACTION tools** (PRD 4.3) with LangGraph `interrupt`, resumable from the UI.
4. **Streaming** of the answer to Streamlit.
5. **Provider swap** (Ollama ↔ Groq/OpenRouter, F6) without changing the graph.
6. **Small and testable:** unit tests without a model, few new dependencies.

## 3. Options

### Option A – Agent as one node (Pydantic AI runs the tool loop)
- **What it is:** one LangGraph node calls `agent.run_sync(query)`. The tools are registered on the Agent, and Pydantic AI calls them and loops until it has an answer. LangGraph only wraps it with guard nodes.
- **Pros:** least code. Pydantic AI validates arguments and sends validation errors back to the model for a retry. The step limit is `UsageLimits(request_limit=…)`.
- **Cons:** the tool loop is hidden inside one node, so the graph trace shows a single step. Confirmation has to go through Pydantic AI's own approval flow (`requires_approval` → `DeferredToolRequests`) and then be bridged to LangGraph's `interrupt` anyway. Tool errors and metrics per call are inside Pydantic AI.
- **Link:** https://ai.pydantic.dev/agents/

### Option B – LangGraph owns the loop, the agent declares tools (recommended)
- **What it is:** the agent gets the tools only as definitions (`ExternalToolset` built from our Pydantic input schemas) and `output_type=[str, DeferredToolRequests]`. Each `agent` node run ends either with a text answer or with the tool calls the model wants. The graph's `tools` node validates the arguments with the tool's Pydantic schema, asks for confirmation with `interrupt()` if the tool is `ACTION`, runs it, and passes the results back with `DeferredToolResults` on the next `agent` step. Prototype: [`r3_prototype.py`](r3_prototype.py) (about 100 lines with comments).
- **Pros:** matches the PRD graph one to one. The step limit is a graph counter from `MAX_AGENT_STEPS`. Every tool call is a graph step (trace, metrics, errors in our code). Confirmation is a plain `interrupt` in the tools node. Native tool calling and typed arguments come from Pydantic AI.
- **Cons:** about 40 more lines than A. Argument validation errors have to be returned to the model by our tools node (A gets this for free). The message history must be stored as JSON in the graph state (see 5.3).
- **Link:** https://ai.pydantic.dev/deferred-tools/ · https://docs.langchain.com/oss/python/langgraph/interrupts

### Option C – Pydantic AI only (no LangGraph)
- **What it is:** drop LangGraph and use the Agent's loop plus `pydantic-graph` for the outer flow.
- **Pros:** one framework, fewer dependencies.
- **Cons:** throws away the LangGraph work merged in COP-5/COP-23 and the PRD architecture, and interrupt/resume with a checkpointer would need to be rebuilt. Course material and the PRD expect a LangGraph graph.
- **Link:** https://ai.pydantic.dev/graph/

### Option D – Keep the text protocol (current `main`)
- **What it is:** the prompt asks the model to write `TOOL_CALL: name(args)` and a regex parses it.
- **Pros:** no new dependency; works with any model.
- **Cons:** the prompt does not list the tools, so models invent names (`MATH Calculator(2, 2)`, `knowledge_base.query(...)`). Arguments are untyped strings. Measured: **4/10** on `tools.jsonl` with `llama3.2:3b` (COP-33 baseline).
- **Link:** `core/graph/graph.py` on `main`

### Option E – LangChain chat model with `bind_tools` + LangGraph `ToolNode`
- **What it is:** `ChatOllama(...).bind_tools(tools)` in the agent node and the prebuilt `ToolNode`/`create_react_agent`.
- **Pros:** the most common LangGraph setup; `stream_mode="messages"` streams tokens with no extra code.
- **Cons:** the PRD chose Pydantic AI for typed agents (PRD 4.2). It needs `langchain-ollama` and `langchain-openai`, with separate provider classes for Groq/OpenRouter, while `core/llm/cloud.py` already speaks the OpenAI API. Not tested here (no new dependencies for a spike that the PRD had already narrowed down).
- **Link:** https://docs.langchain.com/oss/python/langgraph/quickstart

## 4. Comparison

| Criterion | A agent node | **B graph loop** | C PAI only | D text protocol | E LangChain |
|---|---|---|---|---|---|
| Tools on `llama3.2:3b` (`tools.jsonl`) | **85 %** | **85 %** | (= A) | 40 % | not tested |
| Tools on `qwen2.5:7b` | **100 %** | **100 %** | (= A) | 70 % | not tested |
| Loop visible in graph / step limit from config | no / `UsageLimits` | **yes / yes** | no graph | yes / yes | yes / yes |
| Confirmation (`interrupt`) | via approval bridge | **direct in tools node** | rebuild | hand-made | `interrupt` in node |
| Streaming to Streamlit | `run_stream` | stream writer (5.4) | `run_stream` | not yet | built in |
| Provider swap | model object | **model object** | model object | client class | provider classes |
| New dependencies | `pydantic-ai-slim[openai]` | `pydantic-ai-slim[openai]` | `pydantic-ai-slim` + drop LangGraph | none | `langchain-ollama`, `langchain-openai` |

## 5. Test results

Hardware: Apple Silicon Mac, macOS, Ollama (Homebrew), Python 3.11, `pydantic-ai-slim[openai]==2.62.0`, `langgraph 1.2.21`. Models from `config/models.yaml`.

### 5.1 Tool selection on `evals/datasets/tools.jsonl`

`python docs/research/r3_bench.py evals/datasets/tools.jsonl --model <model> --runs 2` (10 cases × 2 runs; pass = right tool, or no tool for the 2 negative cases, and a non-empty answer within 4 steps). Option D numbers come from `python evals/run_evals.py --dataset evals/datasets/tools.jsonl` (COP-33), 1 run.

| Model | A agent loop | B graph loop | D text protocol |
|---|---|---|---|
| `llama3.2:3b` | 17/20 (85 %), median 4.2 s | 17/20 (85 %), median 4.9 s | 4/10 (40 %), median 4.6 s |
| `qwen2.5:7b` | **20/20 (100 %)**, median 9.5 s | **20/20 (100 %)**, median 9.8 s | 7/10 (70 %), median 17.0 s |

With native tool calls, `llama3.2:3b` always picked the right tool when one was needed. Its only failures were the negative cases ("Hi! How are you?", "What is 2 + 2?"), where it called a tool anyway, and passing `cost_per_1k=0`, which the schema (`gt=0`) correctly rejects. With the text protocol, the same model invented tool names and argument formats.

### 5.2 Prototype runs (`r3_prototype.py`)

`create_reminder` is an `ACTION` tool (typed: `text: str`, `minutes: int` 1–1440).

| Run | Result |
|---|---|
| "Remind me to submit the sprint retro in 30 minutes", confirm **y** | `interrupt` payload `{'tool': 'create_reminder', 'args': {'text': 'Submit the sprint retro', 'minutes': 30}}`. Typed args were right on every run. |
| Same, confirm **n** | Tool not run; the model gets "The user declined". |
| Structured final output (`output_type=[Answer, DeferredToolRequests]`) on `llama3.2:3b`, 3 runs | **0/3:** the model kept calling the tool again until the step limit (4). |
| Plain-text final output (`output_type=[str, DeferredToolRequests]`) on `llama3.2:3b`, 3 runs | **2/3** correct answers in 2 steps. 1 run wrote the tool call as JSON text. |
| Scripted model (`FunctionModel`, no Ollama) | 2 steps: tool call → `ToolReturnPart` reaches the model → answer. Confirms the graph wiring, so the loops above are model behaviour. |
| Structured final output on `qwen2.5:7b`, 3 runs | **0/3:** same as `llama3.2:3b`, it called the tool again until the step limit (4). |
| Plain-text final output on `qwen2.5:7b`, 3 runs (the prototype's default) | **3/3:** "I've set a reminder for you to submit the sprint retro in 30 minutes." in 2 steps each time. |

**Finding:** on our local models, use a **plain-text final answer** and keep the typing in the tools (Pydantic input schemas). Structured final output, meaning one more "output tool", is what made `llama3.2:3b` loop.

### 5.3 Checkpointing

`interrupt` needs a checkpointer, which serialises the graph state. Pydantic AI message objects in the state trigger LangGraph's "Deserializing unregistered type pydantic_ai.messages…" warning, and that will be **blocked** in a future LangGraph version. The prototype stores the history as JSON (`ModelMessagesTypeAdapter.dump_python(..., mode="json")`) and pending calls as plain dicts. With that, no warnings, and resume works.

### 5.4 Streaming

The agent node sends text with LangGraph's `get_stream_writer()`, and the UI reads `graph.stream(..., stream_mode=["custom", "updates"])` and feeds `st.write_stream`. Token-level streaming inside the node would use `agent.run_stream_sync(...).stream_text(delta=True)` and call the writer per delta. The prototype sends the final text as one chunk. Per-token streaming was not tested in this spike and belongs with the chat page (COP-46).

### 5.5 Swap to Groq

`make_model("groq")` returns `OpenAIChatModel("openai/gpt-oss-20b", provider=OpenAIProvider(base_url="https://api.groq.com/openai/v1", api_key=GROQ_API_KEY))`. The graph, tools and state don't change. Not run live in this spike: there is no Groq key on the test machine. The model object builds, and in the R5 spike `openai/gpt-oss-20b` passed 4 of 5 tool cases on Groq (it invented an argument on the no-argument health tool). The `groq` extra of pydantic-ai is not needed, because the OpenAI-compatible provider is enough (same as `core/llm/cloud.py`).

## 6. Recommendation

**Option B: LangGraph owns the loop, and a Pydantic AI agent node declares typed tools through `ExternalToolset`.** It scores the same as A on tool calling, and it is the only option where the PRD graph, the config step limit, the per-tool confirmation and tool error handling all live in our code where we can test them. That is exactly what COP-34 (B-03) asks for.

Rules for COP-34 from this spike:
- Final answer as **plain text**. The typing goes in the tool input schemas (`ToolRegistry.TOOL_SCHEMAS`), and the risk level decides whether `interrupt` is needed.
- Keep the graph state **JSON-serialisable** (messages via `ModelMessagesTypeAdapter`).
- Validate tool args in the tools node and send validation errors back to the model as the tool result (so `cost_per_1k=0` becomes a retry, not a crash).
- Pin `pydantic-ai-slim[openai]` (2.62.0 here). Set `PYDANTIC_AI_NO_BANNER=1` so the CLI banner doesn't print in the app.

What we lose by not choosing the others: A's free argument-retry loop (we add ~10 lines for it), and E's built-in token streaming.

## 7. Decision (filled in after the team discussion)
- **Decided:** –
- **Reason:** –
- **Follow-up tickets:** COP-34 (B-03 compiled graph with the agent node), COP-7 (F6-02 fallback uses the provider swap)
