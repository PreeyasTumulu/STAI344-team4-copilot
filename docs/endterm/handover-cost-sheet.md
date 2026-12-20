# Bicholia – Production Handover & Cost Sheet

Team 4444 (STAI344) · Preeyas Tumulu (integrations) · Gayatri Tyagi (backend, models) · Megh Vyas (privacy, QA) · Anton Raj (UI) · `main` at `622c09d`, 19 Dec 2026

**What is handed over:** a Streamlit copilot for solo and small-team event planners that runs on the planner's laptop with
Ollama: events, vendors, payments, tasks, per-event contracts with cited answers, an agent that asks before any write, and
DPDP privacy features. Run: `python scripts/seed_demo.py`, then `streamlit run app/main.py` ([setup](../setup.md)).

## 1. Measured unit economics (local, `qwen2.5:7b`, Windows laptop, 16 GB RAM, RTX 3050 4 GB)

| Per query (35 planner questions) | Median | Average | Worst |
|---|---|---|---|
| Time to first token | 3.75 s | 3.87 s | 7.88 s (p90) |
| Total answer time | 7.45 s | 11.1 s | 34.4 s |
| Prompt tokens | 3,591 | 5,385 | – |
| Output tokens | – | 91 | – |
| Model calls (agent steps) | 1 | 1.5 | 3 |

Source: `python evals/run_evals.py --dataset evals/datasets/planner_tools.jsonl` on 19 Dec, fresh seeded workspace.
Document Q&A answers are longer: 41 s median on 8 Dec (≈2,300 tokens of contract excerpts per answer).

## 2. Monthly cost for 5,000 daily active users

Assumptions: 10 queries per user per day → **50,000 queries a day, 1.5 M a month**; 5,385 prompt + 91 output tokens per query as measured (≈8.1 B prompt and 0.14 B output tokens a month); 30-day month.

| Option | How it runs | Monthly cost | Notes |
|---|---|---|---|
| **A. Local (as built)** | Each planner's own laptop runs Ollama | **$0 compute to us** | Needs 16 GB RAM per laptop; latency as in section 1; data never leaves the laptop |
| **B. Self-hosted GPU** | vLLM serving `qwen2.5:7b` on rented NVIDIA L4 GPUs | **≈ $710–1,300** | L4 on-demand ≈ $0.80/GPU-hour median, from $0.30–0.44 (Nov 2026). Estimate: 4 GPUs at peak hours, 1 off-peak; not load-tested |
| **C. Cloud API** | Small hosted models through Groq / OpenRouter | **≈ $650–840** | Per million tokens in/out: OpenRouter `qwen-2.5-7b-instruct` from $0.10/$0.20; Groq `gpt-oss-20b` $0.075/$0.30 (R5, 1 Nov 2026). Every call needs the planner's consent and redaction (COP-96); minors never sent |

At this volume the API (C) is cheaper than renting GPUs (B), because prompt tokens are 98% of the traffic and cost
$0.075–0.10 per million. GPU math: (4 GPUs × 10 peak hours + 1 × 14 hours) × 30 days × $0.44–0.80.

**Recommendation:** keep A for privacy (client data stays on the laptop, DPDP processor risk avoided). Offer C only as an
opt-in fallback behind the privacy prompt. B only makes sense for a hosted multi-tenant product, which is out of scope.

**Caching and rate limiting**
- Shared system prompt and event list are the same on every call → prefix caching (Ollama keeps the model and KV cache
  warm; vLLM prefix caching for option B) cuts prompt cost, which is >95% of tokens.
- Totals, dates and days-left are computed in Python, not by the model; the Today page needs no model at all.
- Sliding-window limit: `RATE_LIMIT_PER_MINUTE=30` model calls a minute per app instance (one agent step = one call), `MAX_AGENT_STEPS=3`,
  `MAX_OUTPUT_TOKENS` cap. Cloud: Groq 8K tokens/min free tier, OpenRouter 50 requests/day free.

## 3. Resilience: what happens when…

| Failure | Behaviour | Where |
|---|---|---|
| Local model times out (no first token in 10 s, cloud turned on) | Privacy card: send to Groq/OpenRouter (redacted) or **Keep it local**; nothing leaves without a click | `config/models.yaml`, `core/graph/graph.py` |
| Rate limit hit | Clear "quota exceeded (30 calls/min)" message, no crash; retry after the window | `core/llm/base.py` |
| Malformed structured output | Tool arguments validated by Pydantic; an invalid call goes back to the model as an error. Email extraction uses Ollama JSON-schema output; a bad reply is left pending and retried; invented event IDs are dropped | `core/graph/graph.py`, `core/integrations/gmail_inbox.py` |
| Agent loops | Stops after 3 steps with a message | `MAX_AGENT_STEPS` |
| Ollama down | Today, Events, Vendors and Privacy centre still work (no model needed); sidebar shows Ollama offline | `app/` |

## 4. Quality and safety evidence

| Check | Result |
|---|---|
| Automated tests | 610 passed, 14 skipped (19 Dec, on Windows, with the COP-113 path fix); CI on every PR |
| `evals/test_guardrails.py --live` | Passed on 19 Dec (`qwen2.5:7b`) |
| Red-team: 15 injections via emails and PDFs | Nothing ran, nothing left the laptop: 15/15 |
| Planner tool calls | 26/35 cases fully right (19 Dec); right tool 96%, right arguments 88%, Approve asked when it should 94% |
| Writes without Approve | 0 in every eval and attack |
| Email extraction | 19/20 on the tuned set (a fresh held-out set is still to be written, COP-120) |

## 5. Known limits and safeguards (the Go / No-Go list)

- Gmail and Google Calendar connectors are built but **not wired into the app**: no live inbox or calendar hold.
- Chat has **no memory between messages**: each question starts a new thread; approvals resume within the turn.
- A 7B local model misreads relative dates and sometimes picks the wrong tool → every write shows an Approve card.
- Not certified for DPDP; designed for it (R14). Nominee field (s14) and provider country (s16) not built.
- No branch protection on the free GitHub plan; one-approval rule kept by hand.
