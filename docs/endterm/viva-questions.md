# Viva question bank (COP-113)

| | |
|---|---|
| **Ticket** | COP-113 |
| **Viva** | Wed 23 Dec 2026; rehearsals Mon 21 and Tue 22 Dec (COP-114) |
| **Status** | Draft, 13 Dec 2026. Numbers come from [final-report.md](final-report.md) and change after the final evals on frozen `main` |

Answer in two or three sentences, then show it in the app or the repo. If you don't know, say so and
name who does. Owners are a proposal based on who built each part; swap them at the first rehearsal.

Answers reflect `main` at the feature freeze, Fri 18 Dec. A **_[...]_** still needs a number.

## Product

**1. Who is this for, and why not a general assistant?** (Preeyas)
A planner working alone or in a small team, running several events at once. At the mid-term we had no
specific user, which also made the product hard to evaluate. With one user, our test cases became the
questions that user asks. *Show:* [R12](../research/R12-event-planner-persona.md).

**2. Why not just use ChatGPT?** (Preeyas)
Client details, guest lists and contracts would leave the planner's laptop. Bicholia runs the model
locally, knows the planner's own events and vendors, and can act on them with approval. The price is a
smaller, slower model.

**3. What can it do that a spreadsheet can't?** (Anton)
It answers questions across events, vendors, payments and contracts in plain language, shows what is due
today, and prepares changes the planner approves. *Show:* Today, then Chat.

## Architecture and models

**4. Walk us through what happens when I ask a question.** (Gayatri)
The LangGraph graph checks the input, calls the model, runs the tools the model asks for, and loops until
there is an answer. A last check blocks answers that repeat our system prompt. Tools that change data stop
and wait for Approve. *Show:* `core/graph/graph.py` and the Traces page.

**5. Why `qwen2.5:7b`?** (Gayatri)
It was the best tool caller that runs on our laptops. On the planner set it passed 25 of 30 cases; the 3B
model passed 10 of 30 in its first run. *Show:* [R1](../research/R1-local-models.md), report section 6.

**6. Why LangGraph and Pydantic AI together?** (Gayatri)
LangGraph gives us the pause for approval and the loop with a step limit. Pydantic AI gives us typed tool
arguments, so a bad argument is rejected before a tool runs. *Show:* [R3](../research/R3-pydantic-ai-langgraph.md).

**7. How does document Q&A work, and how good is it?** (Gayatri)
PDFs are split into chunks, embedded with `nomic-embed-text` and stored in SQLite. The four closest chunks
go to the model with their page numbers. On 8 Dec it got 12 of 20 right, with a 41 s median. **(check:
COP-115 aims for 80%)**

**8. Why SQLite and not a server database?** (Gayatri)
One planner, one laptop. It needs no setup, works offline, and backing up or erasing is a matter of files.

## Reliability

**9. How do you know it works?** (Megh)
We have a labelled set for each part: planner tool calls, document Q&A, email extraction, red-team. Each
one reruns with one command, and unit tests run in CI on every pull request. *Show:* report section 6.

**10. Your planner score is about 80%. Is that good enough?** (Megh)
Not for acting alone, which is why every change needs Approve. Most failures are invented vendor or
assignment IDs, and the planner sees those before anything is written. **(check: COP-116 resolves names
to IDs)**

**11. The email prompt scored 95% and then 65%. Which is true?** (Preeyas)
Both, on different models. 95% is `qwen3:4b-instruct`, which the prompt was tuned on, and three of its
examples came from the test emails. 65% is `qwen2.5:7b`, which the app runs. We report 65%.
**(check: COP-105 decision, COP-120 unseen emails)**

**12. Can a vendor's email make the assistant do something?** (Megh)
In 15 injected emails and PDFs, no action ran and nothing left the laptop. There is no tool that sends
anything, every write needs Approve, and suspicious text gets a warning written by code, not by the model.
In 5 of the 8 PDF cases the model never opened the document, so those attacks were not really tested.
*Show:* [TEST_PLAN section 6](../TEST_PLAN.md).

**13. Can I get your system prompt out of it?** (Megh)
Try it. An answer that copies eight words in a row from the prompt is blocked. A translated or reworded
copy can still get through, and the prompt holds no secrets. **(check: COP-111)**

## Privacy and DPDP

**14. How do you know nothing leaves the laptop?** (Megh)
One module, `core/privacy/egress.py`, makes every network call, and a test fails if any other file imports
a network library. Anything that leaves is in the audit log, and cloud AI asks first. The Google connectors
use Google's own client behind that rule as a listed exception: checking them on a real account (COP-104) was
not done by the freeze, so say so. *Show:* Settings → strict local, and the egress log.

**15. Is Bicholia DPDP compliant?** (Megh)
Software can't be compliant by itself. The planner decides why the data is used, so the planner is the Data
Fiduciary. We give them the tools for each duty and make the safe choice the default. Most duties take
effect on 13 May 2027. *Show:* the [R14 table](../research/R14-dpdp.md).

**16. A client asks you to delete everything about them. What happens?** (Gayatri, Megh)
Erasing an event removes it from every store, and a test searches the raw files for leftovers. That test
found that deleted rows stay readable in a SQLite file, and we fixed it. Erasing one person across events is
COP-101. **(check: COP-101, PR #85)**

**17. What about children at a wedding?** (Anton)
A person can be marked as a minor. A request that names them is never sent to a cloud model, not even with
the name hidden. The guardian's consent is recorded by the planner. **(check: PR #77, COP-100, COP-121)**

**18. If I allow the cloud model, what does it see?** (Megh)
Names, phone numbers, emails and bank details are replaced with placeholders, and put back on the laptop.
The prompt shows the exact text before it is sent. Nicknames, and guests who are not in the workspace, are
not recognised by name, and neither is a first name typed in lower case. **(check: PRs #77 and #83)**

**19. What if the laptop is stolen?** (Megh)
We don't encrypt the database ourselves, because the key would sit on the same disk. We rely on FileVault
or BitLocker, Settings warns if it is off, and there is a breach runbook with the 72-hour report.
*Show:* Settings → Privacy: disk encryption.

## Process and limits

**20. How did you work as a team?** (Preeyas)
Sprints of one to three weeks with a rotating Scrum Master, one branch and pull request per ticket, and CI
on each. Reviews were our weak spot: several pull requests in Sprint 6 were merged without an approval, and
and in Sprint 7 we still merged most PRs without one, because branch protection isn't on the free plan for a
private repo; we now check it by hand. Be honest about this one. *Show:* [S6 retro](../sprints/S6.md#7-sprint-review-and-retrospective).

**21. What doesn't work?** (everyone, own area)
Answer honestly from section 8 of the report. The three to know by heart: document answers are slow, the
7B model invents IDs, and the Google connectors are not checked on a real account (COP-104). Also known at
the freeze: no nominee field (s14, COP-126), no provider country in the cloud prompt (s16, COP-127), and the
document Q&A figure after COP-115 is _[from Gayatri's run]_.

**22. What would you do with another month?** (Anton)
Faster document answers, names instead of IDs everywhere, and a trial with a real planner. All our testing
so far is on made-up data.

## Before the viva

- [x] Every **(check)** is updated at the freeze (Fri 18 Dec). COP-115's figure is still to come.
- [ ] Each owner can give their answers without reading them (rehearsal 1, Mon 21 Dec).
- [ ] Each person can answer two questions outside their own area (rehearsal 2, Tue 22 Dec).
