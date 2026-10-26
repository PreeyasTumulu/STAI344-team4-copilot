## Ticket
COP-xx: <link to Jira ticket>

## What changed
-

## How to test
1.

## Definition of Done metrics
Required if this PR changes prompts, models, the graph or tools. Otherwise write "n/a – no model logic changed".
How to measure each metric: [docs/TEST_PLAN.md](../docs/TEST_PLAN.md#5-definition-of-done-metrics). Before = `main`, After = this branch, same machine and dataset.

| Metric | Before | After |
|---|---|---|
| Model / provider | | |
| Latency – first token (s) | | |
| Latency – total (s) | | |
| Tokens in / out (real or simulated?) | | |
| Eval score (dataset) | | |
| Guardrail suite (real model) | pass / fail | pass / fail |

## Checklist
- [ ] PR title starts with the ticket key (`COP-xx: ...`)
- [ ] Acceptance criteria of the ticket are met
- [ ] No hardcoded prompts, model names, keys or personal paths
- [ ] Tests added/updated; `python -m pytest evals/ -v` passes locally
- [ ] Bug fix: includes a test that failed before the fix
- [ ] Prompt changes are a new version / version bump in `prompts/`
- [ ] Docs updated (README / setup / research file) if behaviour changed
- [ ] Reviewer requested; Jira ticket moved to In Review with the PR link
