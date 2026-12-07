# Observability (PRD X2, COP-83)

Decided in [R11](../../docs/research/R11-observability.md): our own SQLite traces, no tracing
tool.

- `traces.py`: `TraceStore` writes one row per finished chat run to `traces.db` (data folder,
  or `BICHOLIA_DATA_DIR`), with its tool calls, timings, tokens and fallbacks. It keeps the
  newest 500.
- `CopilotGraph` records a run when it finishes (`record_traces=False` turns it off). While a run
  or resume is active, `traces.current_trace()` returns its id, and the egress gate writes it as
  `trace_id` on every audit line.
- Shown on the **Traces** page (`app/pages/7_Traces.py`, linked from Settings).

Not stored: answers, prompts, tool output. The question is cut to 200 characters.
