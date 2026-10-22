## Ticket
COP-xx: <link to Jira ticket>

## What changed
-

## How to test
1.

## Definition of Done metrics
Required if this PR changes prompts, models, the graph or tools. Otherwise write "n/a – no model logic changed".

| Metric | Before | After |
|---|---|---|
| Model / provider | | |
| Latency – first token (s) | | |
| Latency – total (s) | | |
| Tokens in / out | | |
| Eval score (dataset) | | |
| Guardrail suite | pass / fail | pass / fail |

## Checklist
- [ ] PR title starts with the ticket key (`COP-xx: ...`)
- [ ] Acceptance criteria of the ticket are met
- [ ] No hardcoded prompts, model names, keys or personal paths
- [ ] Tests added/updated; `pytest evals/` passes locally
- [ ] Docs updated (README / setup / research file) if behaviour changed
- [ ] Reviewer requested
