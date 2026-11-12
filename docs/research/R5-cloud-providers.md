# R5 – Cloud providers: Groq vs OpenRouter

| | |
|---|---|
| **Ticket** | COP-27 (R5) |
| **Owner** | Preeyas Tumulu · Reviewer: Megh Vyas (F6 owner) |
| **Timebox** | 4 hours (actual: fill in when closed) |
| **Date** | 1 November 2026 |
| **Status** | Tested; waiting for Megh's review and the team decision |

## 1. Question

Which cloud provider should F6 use as the default when the user turns cloud on, and in what order should the copilot fall back when the local model fails or is too slow?

## 2. Criteria

In order of importance:

1. **Tool calling:** the fallback has to run the same agent and tools as the local model.
2. **Free-tier limits:** the team has no budget, and evals use requests too.
3. **Latency:** PRD target is under 2 s to first token (exact budget is an open decision in P-08).
4. **Privacy:** what the provider keeps, and whether it can train on prompts. Users will send personal documents.
5. **Python support:** must work through Pydantic AI (PRD 4.2) and plain HTTP.

## 3. Options

### Option A – Groq free plan only
- **What it is:** one provider running a small set of hosted models on its own hardware.
- **Pros:** every hosted model supports tool use; retention can be switched off; one behaviour to test.
- **Cons:** if Groq is down or the limit is reached, there is no cloud fallback. 8K tokens per minute is tight once RAG context is added.
- **Link:** [Groq rate limits](https://console.groq.com/docs/rate-limits)

### Option B – OpenRouter free models only
- **What it is:** one API in front of many providers, with 14 free model routes that support tools.
- **Pros:** built-in model fallback through the `models` parameter; many models through one key.
- **Cons:** 50 free requests a day without credits. Only one free tool model has a zero-retention endpoint. In testing, two of the four free routes tried were mostly rate-limited upstream, and the other two took about 4 s to first token.
- **Link:** [OpenRouter limits](https://openrouter.ai/docs/api-reference/limits)

### Option C – OpenRouter with purchased credits
- **What it is:** Option B after buying at least 10 credits, which raises the free cap to 1,000 requests a day and opens paid models.
- **Pros:** zero-retention endpoints for `qwen/qwen-2.5-7b-instruct`, the same model family we chose locally in R1.
- **Cons:** costs money, which nobody has agreed to. A free model that falls back to a paid one is charged at the paid rate.
- **Link:** [OpenRouter model fallbacks](https://openrouter.ai/docs/guides/routing/model-fallbacks)

### Option D – Groq first, OpenRouter free as second fallback
- **What it is:** local, then Groq, then OpenRouter free models.
- **Pros:** free; a Groq outage or limit does not end the session; the OpenRouter 50-a-day cap matters less because it is the last resort.
- **Cons:** two providers to configure and test, and a user needs two keys for the full chain.

### Option E – Groq first, OpenRouter paid as second fallback
- **What it is:** Option D, restricting the last step to paid zero-retention endpoints.
- **Pros:** the strongest privacy of the combinations.
- **Cons:** same cost problem as Option C, for a step that should rarely run.

Other providers were left out because the PRD and this ticket name these two.

## 4. Comparison

Checked on 1 November 2026. Limits and free model lists change, so recheck before F6-01.

| Criterion | Groq (free plan) | OpenRouter (free models) |
|---|---|---|
| Requests per minute | 30 (`gpt-oss-20b`, `gpt-oss-120b`, `qwen3.8-27b`) | 20 |
| Requests per day | 1,000 | 50, or 1,000 after buying at least 10 credits |
| Tokens per minute / day | 8K / 200K | Not stated on the limits page |
| Tool calling | All hosted models | 14 of 15 free routes, including the `openrouter/free` router |
| Parallel tool calls | Yes on Llama and Qwen; no on `gpt-oss` models | Depends on the model |
| Default retention | None, except logs for reliability and abuse, kept up to 30 days | Depends on the provider behind each route |
| Zero retention | Any customer can turn it on in Data Controls | Per account or request; 1 of the 14 free tool routes has a listed endpoint |
| Training on prompts | Not stated on the data page | Account setting can block providers that may train; applies to paid and free models separately |
| Pydantic AI | Native: `groq:<model>`, `GROQ_API_KEY` | Native: `openrouter:<model>`, `OPENROUTER_API_KEY` |
| Plain HTTP | OpenAI-style API at `https://api.groq.com/openai/v1` | OpenAI-style API at `https://openrouter.ai/api/v1` |

**Points to check while setting up:**

- **Llama models on Groq:** `llama-3.3-70b-versatile` and `llama-3.1-8b-instant` are listed as production models at "contact sales" pricing, and they are missing from the published free-plan table. Our free key got HTTP 404 on both, and the key's model list does not include them.
- **8K tokens per minute:** by the arithmetic, a request carrying 2,000 tokens of prompt and RAG context allows about four requests a minute, well below the 30-request limit.
- **Paid prices for later:** per million tokens, input/output. `gpt-oss-20b`: Groq $0.075/$0.30, OpenRouter from $0.03/$0.13. `qwen-2.5-7b-instruct`: OpenRouter from $0.10/$0.20.

## 5. Test results

Run once on Sun 1 Nov 2026, about 19:10 IST, from one Windows 11 machine on free keys. It needs `GROQ_API_KEY` and `OPENROUTER_API_KEY` in `.env`.

```
python evals/r5_cloud_latency.py
```

- **Script:** `evals/r5_cloud_latency.py` streams each request and records first-token time, total time and tool calls. Raw results go to `evals/r5_results.json`.
- **Dataset:** `evals/datasets/r5_prompts.jsonl`, with 10 questions and 5 tool prompts.
- **Differs from the ticket:** the ticket asks for the same 10 prompts as R1, but R1 only published one-line summaries (point 1 of Megh's COP-10 review). The questions are rebuilt from those summaries, and the tool prompts are R1's own wording, so the results are not a strict comparison with R1.
- **Tool pass rule:** the right tool, valid JSON, all required arguments and no invented ones.
- **Request use:** up to 15 per model. OpenRouter counted 37 of the 50 free daily requests after the runs and probes, and the counter suggests upstream 429s were not counted.

| Provider | Model | Answered | Median first token (s) | Slowest first token (s) | Median total (s) | Tool cases passed | Errors |
|---|---|---|---|---|---|---|---|
| Groq | `openai/gpt-oss-20b` | 15/15 | 0.75 | 1.22 | 0.77 | 4/5 | none |
| Groq | `openai/gpt-oss-120b` | 15/15 | 0.88 | 1.71 | 1.00 | 4/5 | none |
| Groq | `qwen/qwen3.8-27b` | 7/15 | 0.35 | 0.37 | 0.74 | 0/5 | HTTP 429 |
| OpenRouter | `openrouter/free` | 15/15 | 3.63 | 22.38 | 4.23 | 4/5 | none |
| OpenRouter | `nvidia/nemotron-3-ultra-550b-a55b:free` | 15/15 | 4.01 | 56.74 | 6.36 | 5/5 | none |
| OpenRouter | `google/gemma-4-26b-a4b-it:free` | 1/15 | 1.45 | 1.45 | 8.91 | 0/5 | HTTP 429 |
| OpenRouter | `xingchen-agi/xing4.0-29b-a4b:free` | 4/15 | 10.20 | 13.43 | 10.81 | 2/5 | HTTP 429 |

**What the failures were:**

- **Both `gpt-oss` models, `t3_health`:** they invented an argument on a tool that takes none (`{"action":"check_services"}` and `{"":{}}`). The other four tool cases passed. `gpt-oss-20b` made the same kind of mistake in the earlier run.
- **`qwen3.8-27b`:** hit HTTP 429 on 8 of 15 requests, including all 5 tool cases, so this says nothing about its tool calling. The cause was not confirmed; the 8K tokens-per-minute limit is the likely one.
- **Gemma and Xing:** the response says "temporarily rate-limited upstream", so the shared provider pool was full, and our daily limit was not the cause.
- **`openrouter/free`:** picked 7 different models across 15 requests. On `t4_no_tool` it called a tool when it should have just replied.

**An earlier run** with a 300-token cap gave `gpt-oss-20b` one empty answer on the reasoning question. It answered 15/15 with the cap at 1,000, so the final run uses that.

**Limits of this test:** one run per prompt, at one time of day, from one network. It measures speed and tool calls, without scoring answer quality. The tool check tests the arguments' names, not whether their values make sense. Free-pool load will vary. R1's local numbers came from a different machine and can't be compared directly. The OpenRouter training opt-out's state during the run was not recorded, and it can affect which routes are available.

## 6. Recommendation

**Option D, with cloud off by default.**

Fallback order for F6:

1. Local `qwen2.5:7b` (R1).
2. Groq `openai/gpt-oss-20b`: it answered everything and stayed under 2 s to first token on every request. `gpt-oss-120b` did too, but was slightly slower with the same tool score. Both are free-plan production models.
3. OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` for when Groq is down or out of quota, with `openrouter/free` behind it through the `models` parameter. Nemotron passed 5/5 tool cases. Set a first-token timeout of about 10 s, because its slowest request took 57 s. This step misses the 2 s target (median 4 s), so it is only a way to keep working.

Three things F6 has to handle:

- **Invented arguments:** validate tool arguments with the Pydantic schemas, and reject or strip unknown ones. Otherwise the `t3_health` failure repeats on `gpt-oss-20b`.
- **Privacy at step 3:** the only free tool route with a zero-retention endpoint (Xing) answered 4/15, so it can't be relied on. Step 3 therefore has no zero-retention guarantee. Users should turn on OpenRouter's training opt-out and be able to turn step 3 off, and F6-01 needs to recheck that the route still works with the opt-out on.
- **Groq privacy:** users should turn on zero retention in Data Controls, and the setup guide should say so.

**Cloud notice (required, PRD F6):** any answer from steps 2 or 3 carries a message like this, including after an automatic fallback:

> External API result from Groq (`openai/gpt-oss-20b`). This needs an internet connection and did not come from your local model.

Local answers show no notice. F6-01 needs the provider and model in the standard result, and U-02 shows the message in the chat.

**What would change this:**

- The team won't accept step 3 without zero retention: drop it (Option A), and show a clear error when Groq is unavailable.
- The team finds budget: Option E gives zero retention at the last step, at OpenRouter's paid rates.
- Real use with RAG context keeps hitting Groq's 8K tokens per minute: revisit with the paid Groq plan or more frequent use of step 3.

**What we lose:** Option D gives up guaranteed zero retention at step 3 and accepts slow, uneven responses there. Free OpenRouter routes change often, so the configured model needs rechecking.

## 7. Decision (filled in after the team discussion)

- **Decided:** to be decided at Sprint 4 planning, Mon 2 Nov
- **Reason:**
- **Follow-up tickets:** F6-01 (providers), F6-02 / COP-7 (fallback)

## Sources

- Groq: [rate limits](https://console.groq.com/docs/rate-limits), [models](https://console.groq.com/docs/models), [tool use](https://console.groq.com/docs/tool-use), [your data](https://console.groq.com/docs/your-data), [OpenAI compatibility](https://console.groq.com/docs/openai)
- OpenRouter: [limits](https://openrouter.ai/docs/api-reference/limits), [privacy and logging](https://openrouter.ai/docs/features/privacy-and-logging), [zero data retention](https://openrouter.ai/docs/guides/features/zdr), [model fallbacks](https://openrouter.ai/docs/guides/routing/model-fallbacks), [models API](https://openrouter.ai/api/v1/models), [ZDR endpoints API](https://openrouter.ai/api/v1/endpoints/zdr)
- Pydantic AI: [Groq](https://pydantic.dev/docs/ai/models/groq/), [OpenRouter](https://pydantic.dev/docs/ai/models/openrouter/)
