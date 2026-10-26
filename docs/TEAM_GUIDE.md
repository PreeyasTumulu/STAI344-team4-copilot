# Team Guide – How we work (Jira, GitHub, Standups)

Read this once fully, then use section 1 as a cheat sheet. The product plan is in [PRD.md](PRD.md); the ticket list is in [JIRA_BACKLOG.md](JIRA_BACKLOG.md).

## 1. The 10 rules (cheat sheet)

1. **No ticket, no code.** Every piece of work has a `COP-xx` ticket in the current sprint before you start.
2. **One ticket = one branch = one PR.** Branch `COP-xx-short-description`, PR title `COP-xx: Short description`.
3. **Never push to `main`.** Everything goes through a PR (team rule, see 3.5).
4. **Every PR needs 1 approval** from someone else, and green CI, before merging.
5. **Prompts live in `prompts/`, settings in `config/`.** Never hardcode a prompt, model name or key.
6. **PRs that touch prompts, models, graph or tools include DoD metrics** (latency, tokens, guardrails, eval score).
7. **Move your ticket on the board the same day** you start, open a PR, or finish.
8. **Every Done ticket has a closing comment** – also (especially) failed experiments.
9. **Blocked for more than half a day? Say it** in the Teams channel and flag the ticket.
10. **Spikes are timeboxed.** When the time is up, write down what you found and stop.

## 2. Jira guide

### 2.1 Board columns and what they mean

| Column | Means | You must |
|---|---|---|
| To Do | In the sprint, not started | – |
| In Progress | You are actively working on it | Assign yourself; max **2** tickets In Progress per person |
| In Review | PR is open and waiting for review | Add the PR link in a comment |
| Done | PR merged (or spike decided) | Add the **closing comment** |

A ticket must not sit in In Progress for more than **3 days** without a comment, and never 7 days (graded). If it is too big, split it.

### 2.2 Creating a good ticket

- **Summary:** verb + specific outcome. Good: "Spike (6 h): Compare 5 vector stores on course PDFs". Bad: "Improve RAG".
- **Work type:** Story (user-visible feature), Task (technical work), Bug, Spike (research – use Task with label `spike` if Spike type is not available).
- **Description:** Goal (1–2 lines) + Acceptance criteria as a checklist + links (PRD section, research file).
- **Fields:** Epic, Assignee, Story points (1, 2, 3, 5 – never more), Sprint, Due date for spikes.
- **Links:** "is blocked by" for dependencies.

### 2.3 Comment templates (copy these)

**Starting work**
```
Started. Plan: <1–2 lines>. Branch: COP-xx-<name>.
```

**PR opened**
```
PR #<n> open: <link>. Reviewer: @<name>.
```

**Closing – success**
```
Done. <What was built in 1–2 lines>.
Results: latency <x> s (first token <y> s), tokens <in>/<out>, guardrails <pass/fail>, eval <score>.
PR #<n> merged, reviewed by <name>. Docs: <file>.
```

**Closing – spike / research**
```
Spike done (<hours> h). Compared: <A, B, C, D, E>.
Decision (team, <date>): <choice> because <reason>. Details: docs/research/<file>.md
```

**Closing – failed experiment (still full marks if documented!)**
```
Tried <approach>. Result: <numbers / what went wrong, e.g. latency 4.2 s, tool calls wrong 6/10>.
Abandoning because <reason>. Next step: <ticket COP-yy or "none">.
```

**Blocked**
```
BLOCKED: <what>. Need: <who/what>. Since: <date>.
```
(Also use the Jira "Add flag" option so it shows on the board.)

### 2.4 Linking Jira and GitHub
The "GitHub for Jira" app shows branches, commits and PRs inside each ticket (Development panel) **only if the ticket key is in the branch name, commit message or PR title**. That is why `COP-xx` must be everywhere.

## 3. Git and GitHub guide

### 3.1 One-time setup
```bash
git clone https://github.com/PreeyasTumulu/STAI344-team4-copilot.git
```
```bash
git config --global user.name "Your Name"
```
```bash
git config --global user.email "you@example.com"
```
Then follow [setup.md](setup.md) for Python, Ollama and the virtual environment.

### 3.2 Daily flow for a ticket

1. Get the latest `main`:
```bash
git switch main
```
```bash
git pull
```
2. Create your branch (ticket key first):
```bash
git switch -c COP-23-add-config-loader
```
3. Work, then commit small steps with the key in the message:
```bash
git add <files>
```
```bash
git commit -m "COP-23: Load model settings from config/models.yaml"
```
4. Push your branch (first time with `-u`, after that just `git push`):
```bash
git push -u origin COP-23-add-config-loader
```
5. Open a PR on GitHub: base `main` ← compare `COP-23-add-config-loader`. Title `COP-23: Add config loader`. Fill in the template. Add a **Reviewer** (right side panel). Move the ticket to **In Review**.
6. If `main` changed while you worked, update your branch:
```bash
git switch main
```
```bash
git pull
```
```bash
git switch COP-23-add-config-loader
```
```bash
git merge main
```
Fix conflicts if any (keep both changes where it makes sense), commit, push.
7. After approval + green CI: click **Squash and merge** (keeps the PR title with the ticket key as the commit on `main`), then **Delete branch**. Move the ticket to Done with the closing comment.

### 3.3 Common mistakes
| Mistake | Fix |
|---|---|
| `git push main` → "'main' does not appear to be a git repository" | The format is `git push <remote> <branch>`: `git push origin <your-branch>` |
| Committed on `main` by accident | `git switch -c COP-xx-name` (moves your commit to a new branch), then push that branch |
| `.env` or API key committed | Tell the Scrum Master immediately; revoke the key; remove from history |
| PR has 30 files from many tasks | Split into one PR per ticket |

### 3.4 Reviewing a PR (everyone reviews)
Go to the PR → **Files changed** → comment on lines → **Review changes** → *Approve* or *Request changes*. Check:
- [ ] Title has the ticket key; the ticket's acceptance criteria are met.
- [ ] No hardcoded prompts, model names, keys or personal paths.
- [ ] Tests added/updated and CI green.
- [ ] DoD metrics present if prompts/models/graph/tools changed.
- [ ] Code is readable; names make sense; no leftover debug code.
- [ ] Docs updated if behaviour changed.

Review within **24 hours** of being requested. Be specific and kind ("Could we move this prompt to `prompts/brief_v1.yaml`?"), not vague ("bad").

**QA review for model-logic PRs.** If a PR touches prompts, models, the graph or tools, also request the **QA owner** (Megh, see [PRD section 10](PRD.md#10-team-and-ownership)) as a reviewer; if the QA owner is the author, the default review partner takes this role. The QA reviewer checks the extra items in [TEST_PLAN.md section 7](TEST_PLAN.md#7-pr-review--qa-checklist): DoD numbers for before *and* after, guardrail suite run with the real model, tests and eval cases added, prompt changes versioned. One approval is still enough to merge (3.5), as long as it covers these checks.

### 3.5 Merge rule for `main` (team agreement)
`main` has no technical branch protection (private repo on a free account), so this is a team rule everyone follows:
- Nobody pushes directly to `main`.
- The PR author **never merges their own PR until another member has clicked Approve** (Review changes → Approve) and CI is green. A comment like "looks good" in Teams is not enough – the approval must be on the PR.
- If new commits are pushed after an approval, ask for a quick re-approval.
- If a PR was merged without an approval by mistake, the author asks for a **post-merge review** on the PR the same day and fixes any findings in a follow-up PR with the same ticket key.
- The Scrum Master checks merged PRs weekly; any PR merged without an approval is raised in the retro.

If the team later wants GitHub to enforce this, activate free GitHub Pro via the Student Developer Pack and add a branch protection rule on `main` (1 approval, CI must pass, no bypass).

## 4. Definition of Done

A ticket is Done only when **all** apply:
- [ ] Acceptance criteria met.
- [ ] Merged through a PR with 1 approval and green CI.
- [ ] No hardcoded prompts/config; secrets only in `.env`.
- [ ] Tests added or updated.
- [ ] For prompt/model/graph/tool changes: DoD metrics in the PR – latency (first token and total; budget 2 s, final value open in PRD 13), tokens in/out, guardrail suite pass/fail, eval score vs previous. How to measure each: [TEST_PLAN.md section 5](TEST_PLAN.md#5-definition-of-done-metrics).
- [ ] Docs updated.
- [ ] Jira closing comment written.

The Scrum Master asks before moving anything to Done: *"Did you run the guardrail tests? Did latency stay under budget?"* If no → it stays In Review.

## 5. Research spikes

1. Ticket titled "Spike (N h): …" with a due date.
2. Copy [research/TEMPLATE.md](research/TEMPLATE.md) to `docs/research/Rx-topic.md`.
3. Find **5–6 options**, compare them against the criteria, run a small test where possible, recommend one.
4. Open a PR with the file; present it in 5 minutes at the next standup "offline" slot or sprint planning.
5. Team decides; write the decision in the file and in the Jira closing comment.
6. Implementation becomes new tickets.

## 6. Ceremonies (1-week sprints, Monday → Monday)

| When | What | Timebox | Output |
|---|---|---|---|
| Monday | **Sprint planning**: pick tickets from backlog, set sprint goal, check every ticket has AC + points + owner | 45 min | Sprint started in Jira; goal posted in Teams |
| Daily | **Standup** (call or async in Teams) | 15 min | Summary posted in Teams |
| Sunday/Monday | **Sprint review**: demo what is Done; show eval numbers | 30 min | `docs/sprints/Sx.md` |
| Sunday/Monday | **Retro**: what went well / what to change / 1 action | 15 min | Same file |
| Weekly | **Backlog refinement**: write/split next sprint's tickets | 30 min | Ready tickets |

### 6.1 Standup – four questions each
1. What did I finish since last standup?
2. What am I doing today?
3. What is blocking me?
4. What did our evals say? (e.g. "new prompt fixed tone but latency +3 s")

If a topic takes more than 60 seconds, the Scrum Master says **"Let's take this offline"** and books a separate call.

### 6.2 Standup summary template (Scrum Master posts in Teams daily)
```
Standup <date> – Sprint <n> (day <x>/7). Sprint goal: <goal>
Preeyas – Done: COP-xx | Today: COP-yy | Blockers: none | Evals: –
Gayatri – Done: … | Today: … | Blockers: … | Evals: …
Megh    – Done: … | Today: … | Blockers: … | Evals: …
Anton   – Done: … | Today: … | Blockers: … | Evals: …
Blockers handled: <what, who, outcome>
Board: <n> To Do · <n> In Progress · <n> In Review · <n> Done
```
Optionally paste the same summary as a comment on the sprint's Scrum-duties ticket (P-05) so it is also visible in Jira.

## 7. Communication (Microsoft Teams)
- Channel **#standup** – daily summaries only.
- Channel **#dev** – questions, PR review requests ("@Gayatri PR #12 ready for review").
- Channel **#decisions** – one message per decision with a link to the research file.
- Reply within the same day on weekdays. Mention people by name when you need them.

## 8. Scrum Master handbook

### Daily
- [ ] Run standup (15 min max), post the summary.
- [ ] Check the board: anything In Progress > 3 days? Anything In Review with no reviewer? Any work without a ticket?
- [ ] Chase blockers; escalate to the instructor if the team cannot resolve one.

### Weekly (before the sprint ends)
- [ ] Every Done ticket has a closing comment.
- [ ] Every merged PR has the key in its title and an approval.
- [ ] PRs touching prompts/models have DoD metrics.
- [ ] Unfinished tickets moved to the next sprint with a comment why.
- [ ] Sprint review + retro written in `docs/sprints/Sx.md`.
- [ ] Self-check against the grading rubric:

| Rubric item | Pts | Check |
|---|---|---|
| Ticket hygiene | 2 | Scoped, timeboxed tickets; none In Progress ≥ 7 days |
| Experiment documentation | 3 | Closing comments, incl. failed spikes |
| Traceability | 2 | Key in every PR title; no direct pushes to main |
| Evaluations in PRs | 2 | DoD metrics in prompt/model PRs |
| Scrum Master efficacy | 1 | Standup summaries posted; blockers handled; task rotation |

### Handover to the next Scrum Master
- [ ] Make them Jira **Administrator** of the space and GitHub repo admin (or keep ownership and give Maintain).
- [ ] Walk through this guide, the board, open blockers and the current sprint goal.
- [ ] Hand over the Teams channels and the standup template.
- [ ] Record the handover in the sprint file and as a Jira comment.
