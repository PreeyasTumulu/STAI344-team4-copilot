# Client demo script

| | |
|---|---|
| **Ticket** | COP-77 (refreshed 19 Dec 2026) |
| **Audience** | A client meeting: an event planner who could use Bicholia, plus the course team |
| **Length** | About 10 minutes, plus questions |
| **Laptop** | One laptop drives everything; presenters swap at the keyboard |
| **Numbers** | [final-report.md](final-report.md#6-evaluation-results) |

Story: **a planner's morning in Bicholia.** Riya runs several events at once and everything stays on her laptop.
The client should leave knowing three things: what it does for a planner, why their clients' data is safe, and
how the team built it in a controlled way.

## 1. Running order

| Time | Who | Part | On screen |
|---|---|---|---|
| 0:00–1:00 | Preeyas | The planner's problem and what Bicholia is | Slide |
| 1:00–2:30 | Anton | Today, Events, Vendors | App, laptop |
| 2:30–5:00 | Gayatri | Ask Bicholia: a lookup, an action with Approve, a contract question | Chat |
| 5:00–6:30 | Megh | Privacy: who sees what, the people register, export and erase | Settings, Chat |
| 6:30–7:30 | Anton | On the phone | Phone |
| 7:30–9:00 | Megh, Preeyas | How we built it: process, tests, eval numbers | Slides, GitHub, Jira |
| 9:00–10:00 | Preeyas | What is not done yet, what we would do next | Slide |

## 2. Script

### Opening (Preeyas)

> A planner keeps vendors, payments, contracts and deadlines in email, spreadsheets and their head. Bicholia
> puts them in one workspace on the planner's own laptop. The AI runs there too, so client details such as
> names and contracts are not sent anywhere unless the planner says yes.

### Today, Events, Vendors (Anton)

1. **Today**: agenda, countdowns, payments due, vendors waiting, tasks. Tick one task.
2. **Events**: the board by stage. Open one event: budget against committed, vendor team, tasks, payments, the
   timeline (run of show) with call times.
3. **Vendors**: the directory; assign a vendor from either page.

> "Everything a planner checks every morning is on one screen."

### Ask Bicholia (Gayatri)

**Pick the event in the switcher first, then ask.** Chat answers about the open event. Rehearse these exact
questions: the small local model is good, not perfect.

1. With **Nexus AI Product Launch Gala** open: `How much do we owe vendors in total for this event, and what is still unpaid?`
2. With **Mehta Royal Wedding** open: `Add a task to the Mehta wedding: confirm stage power points, due 25 Dec.`
   Use a date, not "Friday": the model got the weekday wrong in testing. Stop on the **Approve card**, read it
   out (event, title, date), then Approve.
3. With the Mehta contracts listed on **Documents** (added by the demo seed): `What is the cancellation clause in the caterer contract?`
   The answer ends with the file and page it came from.

> "The model can read freely. Anything that writes waits for Approve, and the card names the event and the
> exact fields. Totals and dates are computed by code, not by the model."

### Privacy (Megh)

1. With cloud turned on and the local model stopped, ask a question: the privacy card appears.
2. Choose **Keep it local**. Nothing was sent.
3. **Traces** and **Settings → Connections**: the egress log shows every call that left the laptop. Only the
   destination is logged, never the content.
4. **Settings → Privacy centre**: client privacy notice, retention, people and guardians. Sunita's Golden Jubilee
   Birthday: Aria Kapoor shows 🧒 Minor with Sunita Kapoor as guardian; Kabir Sharma shows ⛔ Consent withdrawn.
5. **Add a person**, tick Minor, no guardian, Save: refused. Pick a guardian and consent form: saved.
6. **Export or erase someone's data**: pick Kabir Sharma, download the JSON, Erase. He is gone from the list;
   the erasure log keeps only counts.
7. In **Chat**, ask about Aria with cloud on: the answer says she is marked as a minor and nothing is sent.

> "A child's details need a guardian's recorded consent before they can be saved, and they never reach a cloud
> model. We built this against India's DPDP Act 2023, as designed-for-compliance, not certified."

### Phone (Anton)

Open the laptop's `tailscale serve` HTTPS address on the phone and show Today.

> Ollama stays on the laptop; the phone only sees the web page, over our private network.

The phone asks for the passcode (`BICHOLIA_PASSCODE` in `.env`) once per browser session; the laptop never does
([phone-access.md](../phone-access.md)). Unlock it before the demo starts.

### How we built it (Megh, Preeyas)

Show, in this order (2 minutes of browsing, not slides only):

1. **Jira board**: tickets per sprint, owners, closing comments.
2. **GitHub**: a merged PR with its `COP-xx` title, review and green CI.
3. **Numbers** ([report section 6](final-report.md#6-evaluation-results)):
   - 587 automated tests pass on frozen `main` (`622c09d`).
   - 15 prompt-injection attacks through vendor emails and contracts: nothing ran and nothing left the laptop.
   - Tool calls: 27 of 35 right (77%) in both runs. The misses are mostly invented IDs, which the Approve step catches.
   - Vendor email extraction: 19 of 20 emails fully right on the test set. **Say it was measured on the same
     emails the prompt was tuned on**; the fresh held-out set was not written (COP-120).

> "We measure the model instead of trusting it, and the safety rules hold whatever the model does."

### What is not done (Preeyas)

Say it plainly. See [report section 8](final-report.md#8-what-is-not-done).

- **Gmail and Google Calendar are not connected in the app yet.** The connectors are written and tested, but no
  page or assistant tool uses them. **Do not claim a live inbox or a calendar hold.** The vendor emails on Today
  come from the demo seed, not from Gmail.
- Reply drafts (#100), one-command setup (#101) and Google tokens in the OS keyring (#99) were merged on 19 Dec,
  after the freeze. They are on `main`, but the evaluation numbers are from frozen `main` (`622c09d`), so do not
  count them in the results.
- The local model is the weak part: it is slower than we want on a laptop, and sometimes picks the wrong tool.

> "Next: connect Google, run a pilot with one real planner, and measure on their real emails."

## 3. Before the demo

- [ ] Latest `main` pulled, `pip install -r requirements.txt` run after the last merge.
- [ ] `ollama list` shows `qwen2.5:7b`, `qwen3:4b-instruct` and `nomic-embed-text`.
- [ ] In `.env`, `RATE_LIMIT_PER_MINUTE=30` (the old default of 5 blocks Chat after one multi-step answer).
- [ ] Fresh demo data, in the terminal that runs the app (made-up names, three contracts, ten vendor emails and
      two minors; needs an empty folder and `nomic-embed-text`):

  ```powershell
  $env:BICHOLIA_DATA_DIR = "$PWD\data\demo"
  python scripts/seed_demo.py
  streamlit run app/main.py
  ```

- [ ] The seed has already added the three contracts: check **Documents** lists them for the Mehta wedding.
- [ ] **Warm the model:** ask one throwaway question in Chat and wait for the answer (a cold start took 16 s).
      Then clear the conversation.
- [ ] Click **Update forecast** on Today once, so a saved forecast exists if the network drops.
- [ ] Phone and laptop on Tailscale; `tailscale serve --bg 8501`. Never use Funnel. Phone unlocked.
- [ ] Never open `.env` or `data/google/` on screen. Notifications off.
- [ ] Send one message at a time: wait for the answer before typing the next.

## 4. If something fails

| Problem | Do this |
|---|---|
| Ollama is down or slow | Show Today, Events and the privacy centre (no model needed), then the eval table instead of Chat |
| Answer is about the wrong event | Check the switcher shows the event you mean, **Clear conversation**, ask again naming the event |
| "I stopped after 3 steps" | Say the model got lost, rephrase shorter, and use it as the reason writes need Approve |
| Chat says the quota is exceeded | `RATE_LIMIT_PER_MINUTE` is still 5 in `.env`; set it to 30 and restart |
| No internet | Everything local still works; show the saved forecast and say it is cached |
| Phone cannot reach the laptop | Narrow the browser window to phone width |
| Model picks the wrong tool | Say so, deny the card, and point at the eval numbers: this is why writes need approval |

## 5. Dry run

- [ ] Not done yet. Record date, who attended, total time and what broke.

## 6. Recording (COP-123)

The recording follows the running order above. The live demo can skip the privacy centre section if time is
short.

### Recording checklist (Sat 19 or Sun 20 Dec)

- [ ] Fresh install on the final main: new virtualenv, `pip install -r requirements.txt`, fresh `data/demo`,
      seed command from section 3.
- [ ] Follow the running order end to end; retake a section if it goes wrong.
- [ ] Never show `.env` or `data/google/`; notifications off.
- [ ] Retake the report and README screenshots on the final UI (desktop and 375 px phone width) with
      `python scripts/shoot_pages.py`, into `docs/endterm/screenshots/`.
- [ ] Link the recording from [final-report.md](final-report.md) and tick "UI screenshots and recording" in
      section 9.
