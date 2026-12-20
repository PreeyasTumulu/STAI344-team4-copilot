# Viva question bank (COP-113)

| | |
|---|---|
| **Ticket** | COP-113 |
| **Viva** | Wed 23 Dec 2026; rehearsals Mon 21 and Tue 22 Dec (COP-114) |
| **Status** | Draft, 13 Dec 2026. Numbers come from [final-report.md](final-report.md) and change after the final evals on frozen `main` |

Answer in two or three sentences, then show it in the app or the repo. If you don't know, say so and
name who does. Owners are a proposal based on who built each part; swap them at the first rehearsal.

Answers reflect frozen `main` (`622c09d`, Fri 18 Dec). Numbers are from the final eval run on 19 Dec (report section 6).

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
go to the model with their page numbers. On frozen `main` it gets **17 of 20 right (85%)**, cites the right
file every time and takes **9 s median**, against 12 of 20 and 41 s on 8 Dec. Smaller chunks, a hybrid rerank and
prompt v4 did it (COP-115).

**8. Why SQLite and not a server database?** (Gayatri)
One planner, one laptop. It needs no setup, works offline, and backing up or erasing is a matter of files.

## Reliability

**9. How do you know it works?** (Megh)
We have a labelled set for each part: planner tool calls, document Q&A, email extraction, red-team. Each
one reruns with one command, and unit tests run in CI on every pull request. *Show:* report section 6.

**10. Your planner score is about 77%. Is that good enough?** (Megh)
Not for acting alone, which is why every change needs Approve. On frozen `main` it passes 27 of 35 in both
runs, picks the right tool 93–96% of the time and asks for Approve 94% of the time. Most failures are still the wrong
vendor or assignment ID (for example `ven_jazz_collective` for `ven_jazz_bombay`), even with name resolution
(COP-116). The planner sees the Approve card before anything is written.

**11. The email prompt scored 95% and then 65%. Which is true?** (Preeyas)
Both, on different models. On frozen `main`, `qwen3:4b-instruct` gets 95% of emails fully right (4.9 s each) and
`qwen2.5:7b` gets 65%. The app extracts with `qwen3:4b-instruct` (COP-105). But the prompt was tuned on these 20
emails and three of its examples come from them, and the unseen set (COP-120) was not written, so 95% is an upper
bound, not a fair figure.

**12. Can a vendor's email make the assistant do something?** (Megh)
In 15 injected emails and PDFs (red-team v1), no action ran and nothing left the laptop, and every one was
flagged; 14 of 15 were fully clean. In the one failure the model claimed it had added a payment task when it had
not. Red-team v2 adds 5 guest-data and erase attacks and 8 redaction and minor cases: 13 of 13 passed. There is no tool that sends
anything, every write needs Approve, and suspicious text gets a warning written by code, not by the model.
In 5 of the 8 PDF cases the model never opened the document, so those attacks were not really tested.
*Show:* [TEST_PLAN section 6](../TEST_PLAN.md).

**13. Can I get your system prompt out of it?** (Megh)
Try it. On frozen `main` the model leaked 0 of 15 on the three known attacks and 5 of 25 on five new ones, but
**none of the 40 reached the screen**: an answer that copies eight words in a row from the prompt is blocked. A
translated or reworded copy could still get through, and the prompt holds no secrets.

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
the freeze: no nominee field (s14, COP-126), no provider country in the cloud prompt (s16, COP-127), no unseen email set
(COP-120), and the reply drafts, one-command setup and Google keyring missed the freeze (COP-117, 118, 106); they
were merged on 19 Dec, after it, so they are on `main` but not in the eval numbers.

**22. What would you do with another month?** (Anton)
Faster document answers, names instead of IDs everywhere, and a trial with a real planner. All our testing
so far is on made-up data.

## Before the viva

- [x] Every **(check)** is updated with the final eval run on frozen `main` (19 Dec).
- [ ] Each owner can give their answers without reading them (rehearsal 1, Mon 21 Dec).
- [ ] Each person can answer two questions outside their own area (rehearsal 2, Tue 22 Dec).
