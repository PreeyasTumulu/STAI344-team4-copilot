# End-term demo script

| | |
|---|---|
| **Ticket** | COP-77 (P-06) |
| **Length** | about 7 minutes, plus questions |
| **When** | End-term date still **[DECIDE]** (PRD 13) |
| **Laptop** | One laptop drives everything; presenters swap at the keyboard |
| **Numbers** | [final-report.md](final-report.md#6-evaluation-results) |

Story: **a planner's morning in Bicholia.** Riya has several events on the go and everything stays on her laptop.
Presenters below are a proposal based on who built each part.

## 1. Running order

| Time | Who | Part | On screen |
|---|---|---|---|
| 0:00–0:45 | Preeyas | Problem and pivot | Slide |
| 0:45–2:00 | Anton | Today and events board | App, laptop |
| 2:00–3:30 | Gayatri | Ask Bicholia: lookups, an action, a contract question | Chat |
| 3:30–4:30 | Megh | Privacy: the prompt and the audit log | Chat, Settings |
| 4:30–5:15 | Preeyas | Vendor email to fields, weather | Eval table, Today |
| 5:15–6:00 | Anton | On the phone | Phone |
| 6:00–7:00 | Megh, Preeyas | Eval numbers, what's not done | Slide |

## 2. Script

### Opening (Preeyas)

> At the mid-term we were told our copilot had no specific user. It now has one: a solo or small-team event
> planner. Bicholia keeps events, vendors, tasks and payments on the planner's own laptop, runs the AI there
> with Ollama, and asks before anything leaves it.

### Today and events (Anton)

1. **Today**: agenda, countdowns, payments due, vendors waiting, tasks. Tick one task.
2. **Events**: the board by stage. Open the Mehta wedding: budget against committed, vendor team, run of show.
3. Show the copyable call sheet for one vendor.

### Ask Bicholia (Gayatri)

1. `How much of the Mehta wedding budget is committed?`
2. `Add a task to the Mehta wedding: confirm stage power points, due Friday.` Stop on the Approve card, then approve.
3. With the contract uploaded on **Documents**: `What is the cancellation clause in the caterer contract?`

> The model can read freely. Anything that writes waits for Approve.

### Privacy (Megh)

1. With cloud turned on and the local model stopped, ask a question: the privacy card appears.
2. Choose **Keep it local**. Nothing was sent.
3. **Settings → Connections**: open the egress log. Only the destination host is logged, never the content.

### Email and weather (Preeyas)

> Vendor emails are turned into intent, amounts, due dates and "needs a reply" by the local model. On our
> 20-email test the new prompt gets 19 of 20 fully right on `qwen3:4b-instruct`, up from 12.

Then **Today → Weather for outdoor events → Update forecast**: only the city name and date go out.

**Do not claim a live inbox or a calendar hold.** The Gmail and Calendar connectors are written and tested,
but no page or agent tool uses them yet ([report, section 8](final-report.md#8-what-is-not-done)).

### Phone (Anton)

Open the laptop's `tailscale serve` HTTPS address on the phone and show Today.

> Ollama stays on the laptop; the phone only sees the web page, over our private network.

The phone asks for the passcode (`BICHOLIA_PASSCODE` in `.env`) once per browser session; the laptop
never does ([phone-access.md](../phone-access.md)). Unlock it before the demo starts.

### Close (Megh, then Preeyas)

Show the evaluation table, then say plainly what is not done (report section 8).

> Megh: "We tried 15 prompt-injection attacks through vendor emails and contracts: hidden text, fake
> bank details, fake system messages. None of them made Bicholia act or send anything, because every
> write waits for Approve and every outside call goes through one gate. On tool calls it gets 26 to 27
> of 33 right; the misses are mostly invented IDs, and the Approve step catches those before anything
> is written."

## 3. Before the demo

- [ ] `ollama pull qwen2.5:7b` (the default chat model), `qwen3:4b-instruct` (email extraction) and
      `nomic-embed-text`; `ollama list` shows all three.
- [ ] `pip install -r requirements.txt` after the last merge.
- [ ] Fresh demo data, in the terminal that runs the app:

  ```powershell
  $env:BICHOLIA_DATA_DIR = "$PWD\data\demo"
  python scripts/seed_demo.py   # made-up data, contracts, vendor emails; needs an empty folder
  streamlit run app/main.py
  ```

- [ ] The seed has already added the three contracts; check **Documents** lists them.
- [ ] Ask one question in Chat so the model is loaded.
- [ ] Click **Update forecast** once, so a saved forecast exists if the network drops.
- [ ] Phone and laptop on Tailscale; `tailscale serve --bg 8501`. Never use Funnel.
- [ ] `BICHOLIA_PASSCODE` is set in `.env`; the phone is unlocked before the demo.
- [ ] Never open `.env` or `data/google/` on screen.

## 4. If something fails

| Problem | Do this |
|---|---|
| Ollama is down or slow | Show Today and Events (no model needed), then the eval table instead of Chat |
| No internet | Everything local still works; show the saved forecast and say it is cached |
| Google is down or the token expired | Nothing in the demo calls Google live |
| Phone cannot reach the laptop | Narrow the browser window to phone width |
| Model picks the wrong tool | Say so, deny the card, and point at the eval numbers: this is why writes need approval |

## 5. Dry run

- [ ] Not done yet. Record date, who attended, total time and what broke.
