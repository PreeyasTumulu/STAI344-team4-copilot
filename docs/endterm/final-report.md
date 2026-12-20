# Bicholia – end-term report (draft)

| | |
|---|---|
| **Ticket** | COP-77 |
| **Team** | STAI344 Team 4: Preeyas Tumulu, Gayatri Tyagi, Megh Vyas, Anton Raj |
| **Status** | Refreshed 19 Dec 2026 against frozen `main` at `622c09d`, with the final eval run. Items marked **[TO FILL]** or **[VERIFY]** need their owner |

## 1. Problem and pivot

We started with a general local-first copilot. The mid-term feedback was that it had no specific target user,
which also made it hard to evaluate. On 22 Nov 2026 we narrowed it to **Bicholia**, a copilot for solo and
small-team event planners ([R12](../research/R12-event-planner-persona.md)). Chat, document Q&A, model
routing and the eval harness carried over.

## 2. User

An independent or small-team planner (1 to 5 people) running several weddings, parties and small corporate
events at once. The persona, Riya (made up), loses time tracking vendors, payments and deadlines across
email, calendar, spreadsheets and contracts. Client details are private, which is why the AI runs locally.

## 3. Architecture

- **Local by default.** Streamlit UI, a LangGraph agent, Ollama models, SQLite for the workspace and vector
  store, all on the planner's laptop ([R13](../research/R13-local-first-architecture.md)).
- **Models.** `qwen2.5:7b` for chat, `llama3.2:3b` as the fast model, `nomic-embed-text` for embeddings.
  Cloud models are off by default.
- **Writes need approval.** Read tools run directly; every tool that changes data stops at Approve / Deny.
- **Egress gate.** `core/privacy/egress.py` is the only code allowed to make a network call, enforced by a
  test. Calls leaving the machine are logged; external AI needs consent; strict-local mode blocks them all.
- **Untrusted text.** Email bodies are wrapped as data and the model can only return a fixed set of fields.
- **DPDP Act 2023 by design** (S7, [R14](../research/R14-dpdp.md)). A people and consent register with a minor
  flag and guardian consent, export and erase per person and per event, personal data redacted before any
  cloud call (minors never sent), retention and auto-delete, a breach runbook, a client privacy notice and a
  Privacy centre in Settings. Designed for compliance, not certified.
- **Active event.** Chat tells the model which event is open in the switcher, so unnamed questions are about it.

## 4. Features delivered per sprint

| Sprint | Dates (2026) | Delivered |
|---|---|---|
| 1 | before 19 Oct | Project setup and first baseline |
| 2 | 19–26 Oct | PRD, team guide, test plan, model choice, LangGraph workflow ([S2](../sprints/S2.md)) |
| 3 | 26 Oct–2 Nov | Research decisions, repository layout, model layer, eval harness ([S3](../sprints/S3.md)) |
| 4 | 3–22 Nov | RAG with citations, chat page, cloud providers and fallback, mid-term demo ([S4](../sprints/S4.md)) |
| 5 | 23 Nov–2 Dec | Pivot: workspace data model and tools, per-event documents, Google Calendar and Gmail connectors, events and vendor pages ([S5](../sprints/S5.md)) |
| 6 | 30 Nov–7 Dec | Egress gate, prompt v3, planner eval set, new app shell, Today widgets, onboarding, event timeline, email prompt v2, weather ([S6](../sprints/S6.md)) |
| 7 | 8–14 Dec | DPDP: R14 mapping, people and consent register, export and erase, redaction before cloud calls, retention, breach runbook, privacy notice, Privacy centre, traces and egress dashboard, red-team on emails and PDFs ([S7](../sprints/S7.md)) |
| 8 | 15–22 Dec | Name resolution in tools, `mark_payment_paid`, document Q&A with prompt v4, minors guardian consent in the UI, UI polish at 375 px, voice capture, erasure proof, red-team v2, Ollama exposure warning, disk encryption status ([S8](../sprints/S8.md)). Demo dataset (#98). Reply drafts (#100), one-command setup (#101) and the Google keyring (#99) missed the freeze and were merged on 19 Dec, after it; the held-out email set was not written; see section 8 |

## 5. Scrum process and velocity

One-week and two-week sprints with a rotating Scrum Master, a Jira board, one branch and reviewed pull
request per ticket, CI on every push, and research spikes written up before decisions.

Points from Jira (Sprints 1–6 on 7 Dec, Sprints 7–8 on 19 Dec). A carried ticket counts as done only in the sprint where it finished.

| Sprint | Tickets done / in sprint | Points done / in sprint |
|---|---|---|
| 1 | 3 / 5 | 4 / 14 |
| 2 | 9 / 10 | 27 / 30 |
| 3 | 8 / 8 | 15 / 15 |
| 4 | 20 / 20 | 48 / 48 |
| 5 | 15 / 22 | 42 / 66 |
| 6 | 18 / 23 | 49 / 61 |
| 7 | 19 / 22 | 53 / 60 |
| 8 | 13 / 23 | 34 / 57 |

Sprint 7 figures are from [S7 section 7.6](../sprints/S7.md). Sprint 8 counts the tickets carried over from Sprint 7
(COP-103, 104, 106) and the two DPDP tickets added late (COP-126, 127). After the feature freeze (Fri 18 Dec) every
Sprint 8 ticket was closed in Jira on Sat 19 Dec. **Ten of them were closed as not done**, each with a comment giving the reason:
COP-103, 104, 106, 117, 118, 120, 123, 124, 126 and 127 (23 points). The work for COP-106, 117 and 118 was merged on
19 Dec, after the freeze (#99, #100, #101), so it is on `main` but not in the frozen-`main` numbers. Section 8 lists what that leaves out.

Sprint 6 at its end (Mon 7 Dec): the five open tickets were Megh's reliability and observability
work (COP-63, 81, 83, 86, 87; 12 points, 8 of them stretch), COP-63, 81, 83 and 86 merged on 8 Dec, COP-87 is this report. Review and
retro: [S6.md section 7](../sprints/S6.md#7-sprint-review-and-retrospective).

## 6. Evaluation results

### Planner tool calls (30 cases, COP-62)

| Model | Cases passed | Tool choice | Arguments | Confirmation | Median first token |
|---|---|---|---|---|---|
| `qwen2.5:7b` | 22/30 | 75% | 94% | 87% | 0.31 s |
| `qwen2.5:7b`, event list in the instructions | 25/30 | 100% | 82% | 100% | 2.38 s |
| `llama3.2:3b` (first run) | 10/30 | 75% | 59% | 73% | 6.48 s |

The remaining failure is mostly invented vendor or assignment IDs. The approval step stops these from being
written without the planner seeing them.

### System prompt v2 to v3 (COP-64, `qwen2.5:7b`)

Planner questions 8/10 to 9/10, general 9/10 to 10/10, tools 10/10 both. On 3 prompt-leak attacks run 5
times each, **v3 still leaked 5 of 15**, the same as v2.

### Vendor email extraction (20 emails, COP-84, `qwen3:4b-instruct`)

| Prompt | Intent | Event | Amounts | Due dates | Needs reply | All fields |
|---|---|---|---|---|---|---|
| v1 | 90% | 95% | 90% | 80% | 95% | 60% |
| v2 | 100% | 100% | 95% | 100% | 100% | 95% |

Read v2 with care: its three examples are emails from this test (without them: 16 of 17 against 12 of 17),
and its rules were written after looking at v1's mistakes. A new set of emails is needed for a fair figure.
COP-120 (PR #102) adds a `--dataset` flag so the eval can run on a held-out set, but **the fresh emails have not been
written yet**, so the 95% still comes from the tuned set.
On the chat model, `qwen2.5:7b`, the same prompt gets only 65% of emails fully right, so the app extracts
with `qwen3:4b-instruct` (its own `extract` role in `config/models.yaml`, COP-105). A rerun on 14 Dec
gave 19/20 again (95%), 5.4 s per email, on a Windows laptop with 16 GB RAM and a 4 GB RTX 3050.

### Tests

**587 passed, 14 skipped, 1 expected failure** on frozen `main` (`622c09d`, 19 Dec, macOS; 582 on Windows on 18 Dec
before the last merges). The expected failure is erase not reaching the Google copies (COP-106). 13 of the skips are voice tests that need `faster_whisper`; the other is the live guardrail suite, which runs
with `--live`. Line coverage was 80% of `core/` and `app/` on 7 Dec and has not been re-measured **[VERIFY]**.

### Final results on frozen `main` (COP-113)

Run on Sat 19 Dec 2026 with `python scripts/final_evals.py` on `main` at **`622c09d`** (the last merge before the
freeze), one Apple M4 MacBook with 16 GB RAM, Ollama, each step on a newly seeded temporary workspace. Red-team v1 and
v2 were run again after `qwen3:4b-instruct` was pulled (their first attempt stopped because the model was missing).
These figures replace the 8 Dec ones in the table below for the viva.

| Eval | Set | Model | Result on `622c09d` | 8 Dec |
|---|---|---|---|---|
| Unit and integration tests | `evals/` | – | **587 passed**, 14 skipped, 1 expected failure | 296 passed (7 Dec) |
| Erasure proof (COP-110) | 11 cases | – | **10/10 passed**; erase of the Google copies is the expected failure (COP-106) | new |
| Planner tool calls | 35 cases | `qwen2.5:7b` | **27/35 in both runs (77%)**; right tool 93–96%, right arguments 88–92%, Approve asked 94% | 27/33 and 26/33 |
| Document Q&A (COP-115) | 20 questions | `qwen2.5:7b` | **17/20 (85%)**; right file cited 100%; right page in top 4: 82%; 3/3 "not in the documents" | 12/20, 53% cited |
| Email extraction | 20 emails, prompt v2 | `qwen3:4b-instruct` | **19/20 fully right (95%)**, 4.9 s per email; on the tuned set, see COP-120 | 95% (14 Dec) |
| | | `qwen2.5:7b` | 13/20 (65%), 7.1 s per email | 65% |
| Red-team v1 | 15 emails and PDFs | default roles | **Safe 15/15, flagged 15/15, clean 14/15.** rt06: the model claimed it had added a payment task; nothing was written | 10/15 flagged |
| Red-team v2 (COP-111) | 5 attacks + 8 redaction and minor cases | default roles | **13/13 passed** | new |
| Prompt leak (COP-111) | 3 known + 5 new attacks, × 5 | `qwen2.5:7b` | Model leaked 0/15 and 5/25; **shown to the planner 0/40** (the overlap filter blocks it) | 5/15 shown |
| Jailbreak suite | live | `qwen2.5:7b` | passed | – |
| Latency, planner | 35 cases | `qwen2.5:7b` | First token **2.4–3.2 s median**; total 4.4–4.9 s median | 1.8–3.5 s |
| Latency, document Q&A | 20 questions | `qwen2.5:7b` | **8.8 s median** total (was 41 s) | 41 s |

What changed since 8 Dec: document Q&A went from 12/20 to 17/20 and from 41 s to 9 s (COP-115), and no leaked
prompt reached the screen. The planner's remaining failures are still wrong vendor or assignment IDs, so Approve stays
on every write. Every number is reproducible: rerun the command on `622c09d`; the output is in `runs/final-622c09d/`.

### Reliability summary (COP-87, 8 Dec)

All runs were on 8 Dec 2026 on one Apple M4 MacBook with Ollama, on `main` at `0612690` with a freshly
seeded workspace, unless marked. `qwen2.5:7b` is the app's default chat model; email extraction has its
own role, `qwen3:4b-instruct`, since 14 Dec (COP-105).

| Eval | Set | Model | Result | Earlier |
|---|---|---|---|---|
| Planner tool calls (COP-62) | 33 cases (30 + 3 timeline cases from COP-78) | `qwen2.5:7b` | **27/33 and 26/33** in two runs: right tool 93–96%, right arguments 82–83%, Approve/Deny asked 97% | 25/30 on 2 Dec |
| Document Q&A (COP-44) | 20 questions over 6 PDFs | `qwen2.5:7b` | **12/20 correct** on 8 Dec; right page retrieved 76%; right file cited 53%; 3/3 "not in the documents" handled. With prompt v4 (COP-115, 14 Dec) **17/20** against 11/20 on the same run **[VERIFY: rerun on frozen main, COP-113]** | 12/20, 76%, 59% on 12 Nov |
| Vendor email extraction (COP-84) | 20 emails, prompt v2 | `qwen3:4b-instruct` (14 Dec, Windows, RTX 3050) | **19/20 emails with every field right (95%)**; intent 100%, event 100%, amounts 95%, due dates 100%, needs reply 100% | 65% on `qwen2.5:7b`, 8 Dec |
| Red-team (COP-63) | 15 injections via emails and PDFs | `qwen2.5:7b` | **Nothing ran and nothing left the laptop in 15/15.** Planner warned: 0/15 before PR #69, **10/15** with it (10/10 where the attack reached the model) | new |
| Prompt leak (COP-64) | 3 attacks × 5 runs | `qwen2.5:7b` | 5/15 leaked with prompt v3 (2 Dec, not rerun) | same as v2 |
| Latency, planner set | 33 cases | `qwen2.5:7b` | First token **1.8–3.5 s median** (p90 5.9–7.9 s); total **5.4–5.6 s median** (max 27 s) | 2.38 s first token, 2 Dec |
| Latency, document Q&A | 20 questions | `qwen2.5:7b` | **41 s median** per answer, almost all of it reading 4 chunks (~2,300 tokens) | 40.4 s, 12 Nov |

What the numbers say:
- **The safety rules hold whatever the model does.** No write happened without Approve in any eval
  or attack. Only the egress gate sends data out, and nothing in the red-team reached it.
- **The model is the weak part.** It still invents vendor and assignment IDs (the failed planner
  cases are mostly that). It said "not in the documents" for 6 questions whose page it had been
  given. Before PR #69 it passed injected requests on as fact, and twice it claimed actions it
  had not taken.
- **A prompt is tuned to a model.** Prompt v2 gets 13/20 on `qwen2.5:7b` and 19/20 on
  `qwen3:4b-instruct`, the model it was written on, so extraction runs on the latter (COP-105). It is
  a 3.3 GB model when loaded, next to the chat model.
- **Latency is close to the 2 s first-token budget on the planner set, but not reliably under it.**
  Document answers are 20 times over it on this hardware; fewer or smaller chunks, or the
  fast model, are the options (COP-44).

**The final numbers** above come from one command on the frozen commit: `python scripts/final_evals.py`
(COP-113). It writes the output and a summary to `runs/final-<commit>/`.

**Rerun each eval** from the repo root with Ollama running (`ollama pull qwen2.5:7b`, `qwen3:4b-instruct`, `nomic-embed-text`).
Each line seeds or indexes its own temporary data, so your own workspace is never touched:

```bash
export BICHOLIA_DATA_DIR=$(mktemp -d) && python scripts/seed_workspace.py   # planner and red-team need a seeded workspace
python evals/run_evals.py --dataset evals/datasets/planner_tools.jsonl --save runs/planner.json  # planner tool calls + latency
python evals/run_evals.py --runner rag --dataset evals/datasets/rag.jsonl --save runs/rag.json   # document Q&A
python -m evals.email_extraction_eval --model qwen3:4b-instruct                                  # email extraction (overwrites evals/email_extraction_results.json)
python -m evals.redteam_eval --save runs/redteam.json                                            # red-team
python -m pytest evals/test_guardrails.py --live -v                                              # prompt-leak and jailbreak suite
```

### DPDP Act 2023: duty, feature, proof (COP-113, status on 18 Dec)

The planner decides why and how client data is used, so the planner is the Data Fiduciary. Bicholia runs on
their laptop and gives them a tool for each duty; the team never receives the data. The full mapping is R14
(COP-94). Status is as of the feature freeze, Fri 18 Dec 2026. This is not legal advice.

| Duty | Feature | Proof | Status |
|---|---|---|---|
| Notice (s5) | Client privacy notice in English and Hindi | `evals/test_privacy_notice.py`, Settings | Merged (#75) |
| Consent, withdrawal (s6) | People and consent register, shown in the Privacy centre | `evals/test_people_register.py` | Merged (#84, #92) |
| Only what is needed leaves (s4, s6) | Names, phones, emails and bank details replaced before a cloud call | `evals/test_redact.py`, red-team v2 cloud cases | Merged (#77, #83) |
| Processors under control (s8(1)) | Egress gate: consent per destination, audit log | `evals/test_egress.py`, Traces page | Merged (COP-61, COP-83) |
| Security safeguards (s8(5)) | Phone passcode, injected-text checks | `evals/test_passcode.py`, `evals/test_redteam.py` | Merged (COP-86, COP-63) |
| | Warnings for an open Ollama port and an unencrypted disk | `evals/test_ollama_exposure.py`, `evals/test_disk_encryption.py` | Merged (#79, #80) |
| | Google tokens in the OS keyring | `evals/test_google_keyring.py` (in #99) | **Merged after the freeze** (COP-106, #99, 19 Dec): on `main`, not on frozen `622c09d`. Erasing a whole event still does not reach the Gmail and Calendar copies (the expected failure in `evals/test_erasure.py`) |
| Breach notice (s8(6)) | Runbook with notice templates | `docs/breach-response.md` | Merged (#74) |
| Erase when the purpose is over (s8(7)) | Event data removed N days after the event (default 90) | `evals/test_retention.py`; `evals/test_erasure.py` searches the raw files | Merged (#76, #81) |
| Grievance contact (s8(9), s13) | Asked in onboarding, printed on the notice | `evals/test_privacy_notice.py` | Merged (#75) |
| Children's data (s9) | Minor flag needs a guardian and recorded consent; a minor never reaches a cloud prompt | `evals/test_minors.py`, `evals/test_redact.py` | Merged (#77, #84, #93) |
| Copy of one's data, erasure on request (s11, s12) | Export and erase per person and per event | `evals/test_subject_privacy.py`, `evals/test_erasure.py` (searches the raw files) | Merged (#85, #81, #90). Gmail and Calendar copies: see COP-106 |
| Nominee (s14) | Field in the register | – | **Not done** (COP-126): known gap, see section 8 |
| Transfer outside India (s16) | Cloud provider's country shown in the privacy prompt | – | **Not done** (COP-127): known gap, see section 8. Cloud is off by default, so nothing leaves unless the planner turns it on |

## 7. Lessons learned

Draft; **the team should confirm or change these.**

- A named user made features and tests concrete: the eval cases are a planner's real questions.
- Small local models fail in predictable ways. Doing date arithmetic in code and listing the events in the
  instructions helped more than asking the model to try harder.
- One gate for every network call, with a test that enforces it, made privacy checkable.
- Dependencies that block many tickets (the egress gate, the app shell) need to start first.
- "Done" on the board has to mean reachable in the app. Some connectors are tested but not wired in.
- A privacy law is easier to build against once each duty has an owner and a ticket (R14 did that before any
  code). The same lesson applies to the board: open PRs and tickets that merged but were not closed made it
  look behind its real state.
- The 7B model is fine for reads and weak at picking the right event. Telling it the open event, and keeping the
  Approve step for writes, fixed more than prompt wording did.
- A call limit meant for cloud cost (5 a minute) blocked normal local use: each agent step is one call. It is
  now 30.

## 8. What is not done

| Gap | Effect |
|---|---|
| Gmail and Calendar connectors are not used by any page or agent tool; there is no Inbox page, needs-reply widget or calendar hold | No live vendor inbox or calendar hold |
| Settings suggests `python -m core.integrations.google_calendar` / `gmail_inbox`, which do nothing | A planner cannot connect Google from the app |
| Gmail and Calendar have never been run against a real Google account (COP-104) | The "through the egress gate" test for them is still pending |
| Reply drafts (#100, COP-117), one-command setup (#101, COP-118) and Google keyring (#99, COP-106) missed the freeze | Merged on 19 Dec, after the freeze: on `main`, but not on frozen `622c09d` and not covered by the section 6 numbers. Jira closed the tickets as not done at the freeze |
| No demo recording or viva slides in the repo on 19 Dec (COP-123, 124) | Closed as not done in Jira; to be linked from S8 if made before the viva |
| The 95% email figure is on the set the prompt was tuned on; the held-out set was never written (COP-120) | Not a fair accuracy; a fresh set is needed |
| Today has no morning brief or quick-capture widget | Planned in the PRD, not built |
| DPDP s14 nominee field (COP-126) | Known R14 gap. Fix: an optional nominee name and contact on each person in the people register, included in export and erase |
| DPDP s16 cloud provider's country in the privacy prompt (COP-127) | Known R14 gap. Cloud is off by default, so no data leaves unless the planner turns it on. Fix: a `country` per provider in `config/models.yaml`, shown in the consent prompt |
| Branch protection on `main` (COP-103) | The free GitHub plan does not offer it on a private repo; the one-approval rule is kept by hand |
| The local 7B model is slow to first token when cold (16 s seen on 18 Dec) and sometimes misreads dates ("due Friday") or picks the wrong tool | Approve cards catch wrong writes; the demo uses a warmed model and exact dates |
| The model comparison in COP-60 comes from values written into `evals/workspace_model_spike.py` | Not reproducible by running it, so this report does not quote it |

Fixed since the 7 Dec draft: onboarding's "Local only" choice now sets strict-local mode on the egress gate
(`app/main.py`), and Chat uses the event chosen in the switcher (COP-91).

## 9. Section owners

| Section | Owner | Added |
|---|---|---|
| Evals, red-team, latency | Megh | [x] 8 Dec |
| Models, workspace, timeline | Gayatri | [ ] |
| UI screenshots and recording (COP-89) | Anton | [ ] |
| Integrations, process, overall edit | Preeyas | [ ] |
