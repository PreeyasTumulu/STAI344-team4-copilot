# R11 – Observability: our own SQLite traces vs a tracing tool

| | |
|---|---|
| **Ticket** | COP-81 |
| **Owner** | Megh |
| **Timebox** | 4 hours |
| **Date** | 8 Dec 2026 |
| **Status** | Presented (recommendation below; decision to confirm in Teams) |

## 1. Question

How should Bicholia record what happened in each answer (model, tool calls, latency, egress
events) for the end-term Traces screen (PRD X2, COP-83), without sending anything off the laptop?

## 2. Criteria

In order:

1. **Local only.** Nothing leaves the laptop, and there's no account or cloud collector. This is the
   product's main promise (R13).
2. **Links to the egress audit log** from COP-61, so one screen shows both "what the agent did" and
   "what left the laptop".
3. **Setup cost for a planner.** One `pip install` and no Docker. Our user isn't a developer.
4. **Works with our stack.** LangGraph 1.2 graph, with Pydantic AI 2.62 as the agent node.
5. **Shows in Streamlit.** The Traces page lives in the app, not in a second web UI.
6. Overhead per answer, disk use and new dependencies.

## 3. Options

### Option A – Our own SQLite traces
- **What it is:** two tables (`traces`, `tool_calls`) in `data/traces.db`, written by the graph when a
  run ends. The egress log lines get the same `trace_id`.
- **Pros:**
  - No new dependency.
  - Same folder and `BICHOLIA_DATA_DIR` rule as the workspace and egress log.
  - The Streamlit page reads it directly.
  - We decide exactly what's stored, for example a shortened question and never document text.
- **Cons:**
  - We write and maintain the schema and the page.
  - No span tree or flame graph.
  - Model-internal timings beyond what we already measure (TTFT, total) aren't captured.

### Option B – Arize Phoenix (self-hosted, local)
- **What it is:** an open-source LLM tracing UI that collects OpenTelemetry/OpenInference spans.
  `phoenix serve` runs locally, and instrumentors exist for LangChain/LangGraph. Pydantic AI emits
  OTel spans with `Agent.instrument_all()` (checked: present in 2.62).
- **Pros:**
  - Proper span trees, token counts and prompt/response views.
  - Evals and datasets are built in.
  - Runs locally.
- **Cons:**
  - `pip install arize-phoenix` adds **84 packages** to our venv (measured with `uv pip install --dry-run`).
  - It's a second server and web UI next to Streamlit.
  - Prompts and documents end up in a second store that our deletion and privacy rules don't cover.
  - It knows nothing about our egress log, so the link would be custom work anyway.
- **Link:** https://github.com/Arize-ai/phoenix

### Option C – Langfuse (self-hosted)
- **What it is:** open-source LLM observability with a hosted cloud and a self-host option.
- **Pros:**
  - Mature UI for traces, sessions, costs and prompt versions.
  - The Python SDK is small (11 packages, measured).
- **Cons:**
  - Self-hosting v3 means Docker Compose with Postgres, ClickHouse, Redis and S3-compatible
    storage (from the Langfuse self-hosting docs; not run here). That's far too much for a
    planner's laptop.
  - The default and easiest path is their cloud, which breaks criterion 1.
- **Link:** https://langfuse.com/self-hosting

### Option D – Plain OpenTelemetry SDK to a local file
- **What it is:** `opentelemetry-sdk` (2 packages) with Pydantic AI's built-in instrumentation,
  exported as JSON lines.
- **Pros:**
  - A standard format.
  - Could be sent to Phoenix later with no code change in the agent.
- **Cons:**
  - Still needs our own reader and page.
  - Raw spans are much noisier than the per-answer summary the screen needs.
  - Pydantic AI's spans include full prompts by default, so we'd have to filter them.

## 4. Comparison

| Criterion | A: own SQLite | B: Phoenix | C: Langfuse | D: OTel to file |
|---|---|---|---|---|
| Local only | Yes | Yes (local server) | Only self-hosted | Yes |
| Linked to egress log | Yes, `trace_id` in each line | Custom work | Custom work | Custom work |
| Setup for a planner | None | 84 packages + a 2nd server | Docker, 4 services | 2 packages |
| Works with LangGraph + Pydantic AI | We call it from the graph | Instrumentors | SDK / callbacks | Pydantic AI built-in |
| Shows in Streamlit | Directly | Separate UI | Separate UI | Own reader |
| New dependencies | 0 | 84 | 11 + server | 2 |
| Write cost per answer | 0.19 ms median (below) | Not measured | Not measured | Not measured |

## 5. Test results

On an Apple M4 laptop with Python 3.11 and SQLite from the standard library, in the project venv:

- **Dependency footprint** (`uv pip install --dry-run <pkg>` against our venv):
  `arize-phoenix` 84 new packages, `langfuse` 11, `opentelemetry-sdk` 2.
- **SQLite trace write**: 500 traces, each with 2 tool calls, one transaction per trace.
  - Median 0.19 ms per trace, p95 0.26 ms.
  - Reading the latest 50 traces takes 0.10 ms.
  - 144 KB on disk for 500 traces.
  - An answer from the local model takes seconds, so writing a trace adds nothing the user can notice.
- Not run: Phoenix and Langfuse servers. Neither passes criteria 1 to 3 well enough to justify
  the time.

## 6. Recommendation

**Option A, our own SQLite traces.** It's the only option that links to the egress audit log out
of the box and needs nothing installed. It also keeps everything in one data folder that the
planner can delete. For one planner, the per-answer summary is what's needed; a span tree isn't.

What we lose: span-level detail and a ready-made eval UI. If we ever need them, Option D can be
added beside A (Pydantic AI's `instrument_all()` and a local Phoenix), as a developer-only tool
and never on by default.

### Trace schema (implemented in COP-83)

`data/traces.db` (or `$BICHOLIA_DATA_DIR/traces.db`), git-ignored like the rest of `data/`:

```sql
CREATE TABLE traces (
    id                TEXT PRIMARY KEY,   -- the LangGraph thread_id; also in egress_log.jsonl as trace_id
    ts                TEXT NOT NULL,      -- ISO time the answer finished
    query             TEXT,               -- the question, cut to 200 characters
    event_id          TEXT,               -- active event, if any
    model             TEXT, provider TEXT,
    status            TEXT NOT NULL,      -- answered | error | kept_local (the user said Keep it local)
    ttft_ms           REAL, latency_ms REAL,
    prompt_tokens     INTEGER, completion_tokens INTEGER, steps INTEGER,
    fallbacks         TEXT,               -- JSON list of {from, to, reason}
    egress            TEXT,               -- consent decision for this run, if one was asked
    error             TEXT
);
CREATE TABLE tool_calls (
    trace_id    TEXT NOT NULL REFERENCES traces(id) ON DELETE CASCADE,
    seq         INTEGER NOT NULL,
    tool_name   TEXT NOT NULL,
    args        TEXT,                     -- JSON
    error       INTEGER NOT NULL,         -- 1 if the tool failed or its arguments were invalid
    declined    INTEGER NOT NULL,         -- 1 if the user said no to an ACTION tool
    duration_ms REAL,
    PRIMARY KEY (trace_id, seq)
);
```

- **Egress link:** while a graph run or resume is active, every line the gate writes to
  `egress_log.jsonl` carries `"trace_id": "<thread_id>"`. Lines from outside a chat (weather
  refresh, Google sync) have `trace_id: null`.
- **What isn't stored:** answers, tool observations (they can hold contract text) and prompts.
  The question is kept, cut to 200 characters, because the screen is useless without it.
- **Retention:** the newest 500 traces. Older ones are deleted when a new trace is written.
  Settings → Traces has a **Clear traces** button.

## 7. Decision (filled in after the team discussion)

- **Decided:** _to confirm in Teams_
- **Reason:**
- **Follow-up tickets:** COP-83 (traces and egress dashboard)
