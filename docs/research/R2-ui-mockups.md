# R2 – UI mock-ups: 3–4 options for the copilot

| | |
|---|---|
| **Ticket** | COP-22 |
| **Owner** | Anton |
| **Timebox** | 8 hours (actual: ~7 hours) |
| **Date** | Drafted 24 Oct 2026 · voted 5 Nov 2026 (carried S2 → S3 → S4) |
| **Status** | Decided |

> Mock-ups are rendered as ASCII wireframes here so they live in the repo, diff in PRs,
> and need no Figma account to review. The same layouts were sketched in Excalidraw during
> the spike; this file is the source of truth for the vote. Every option covers all five
> required screens from [PRD §6](../PRD.md#6-ui-plan).

## 1. Question

Which single UI direction do we build the Streamlit app shell (U-01 / COP-35) from? We
need one agreed layout for navigation, the chat screen, and where metrics / sources /
confirmation cards live, before anyone writes page code.

## 2. Criteria

In priority order for this project:

1. **Native in Streamlit 1.32** — buildable with `pages/`, `st.chat_message`, `st.chat_input`,
   `st.write_stream`, `st.popover`, `st.expander`, columns and the sidebar. No custom React,
   no third-party components we have to vet.
2. **Chat is the centre of gravity** — it is the home screen and the demo path. It must feel good.
3. **Shows the things that make us different** — streamed answer, source chips (RAG), the
   Approve/Deny confirmation card (computer automation), and the metrics line (model · latency · tokens).
4. **Readable under failure** — Ollama down / model not pulled must degrade to a clear message,
   not a wall of red.
5. **Low build cost** — mid-term demo is close; we want a shell we can fill in page by page.
6. **Personal-desktop feel** — one user, local-first, calm. Not an enterprise admin console.

## 3. Options

### Option A – "Sidebar Classic" (nav rail + single content column)

The PRD starter layout. A left nav rail lists the screens and pins model + Ollama status at
the bottom; the main area is the active screen. One column, no surprises.

**Chat**
```
┌───────────────┬──────────────────────────────────────────────┐
│  🤖 AI Copilot │  💬 Chat                                      │
│               │  ┌────────────────────────────────────────┐  │
│  ● Chat       │  │ you: summarise my ML lecture pdf       │  │
│  ○ Today      │  │ copilot: The lecture covers… ▌         │  │
│  ○ Documents  │  │   ▸ Sources (2)   [ml_w3.pdf p.4] …    │  │
│  ○ Settings   │  │   qwen2.5:7b · TTFT 0.4s · 1.4s · 212t │  │
│  ○ Traces     │  └────────────────────────────────────────┘  │
│               │  ┌─ Confirm action ─────────────────────┐    │
│  Model:qwen2.5│  │ open_app("Spotify")   [Approve][Deny] │    │
│  Ollama: ● up │  └───────────────────────────────────────┘    │
│               │  [ Type a message…               ] [🎤][➤]   │
└───────────────┴──────────────────────────────────────────────┘
```
**Onboarding** — a one-page form in the main column (profile → model → folders → apps →
calendars → voice) with a progress caption; no separate wizard chrome.
**Today** — stacked cards: morning brief, today's events, weather.
**Documents** — table of indexed files (name · pages · chunks · indexed-at) + "Add folder" input + "Re-index".
**Settings** — grouped sections: Model & provider · Cloud (off) · Connections · Allowed apps · Voice.

- **Pros:** 1:1 with Streamlit's native multipage + sidebar; cheapest to build; nav + status
  always visible; each screen is independently fillable (perfect for stacked PRs COP-46/47/48).
- **Cons:** looks like "default Streamlit"; sources/confirmation stacked inline can get tall on long answers.
- **Link:** Excalidraw frame "A — sidebar classic".

### Option B – "Command Console" (dark, dense, observability-first)

A power-user dashboard. Thin top command bar, a persistent metrics strip, chat rendered as a
transcript, and a **right-hand context drawer** (columns) for sources and tool traces.

**Chat**
```
┌────────────────────────────────────────────────────────────────────────┐
│ AI COPILOT   ⌘K  │ qwen2.5:7b │ ● ollama up │ 5 req · p50 1.2s │ ⚙ 🎤   │
├──────────────────────────────────────────────┬─────────────────────────┤
│ › summarise my ml lecture pdf                │  CONTEXT                 │
│   The lecture covers gradient descent… ▌     │  ▸ ml_w3.pdf  p.4  0.82  │
│   ┌ confirm ─ open_app("Spotify") [Y][N] ┐   │  ▸ ml_w3.pdf  p.5  0.71  │
│   └──────────────────────────────────────┘   │  TOOL TRACE              │
│   qwen2.5:7b · TTFT 0.4s · 1.4s · 212 tok    │  search_documents  12ms  │
├──────────────────────────────────────────────┴─────────────────────────┤
│ [ Type a message…                                            ] [🎤][➤]  │
└────────────────────────────────────────────────────────────────────────┘
```
**Onboarding** — dark full-screen stepper with a progress rail on the left.
**Today / Documents / Settings** — dense data tables and inline editors, same dark shell.

- **Pros:** makes our telemetry (TTFT, tokens, tool traces, guard results) a first-class citizen;
  the right drawer keeps sources out of the message flow; "feels like a real tool".
- **Cons:** most build cost — right drawer is a `st.columns` hack that reflows awkwardly on
  narrow screens; the dense look fights Streamlit's generous default spacing; risks feeling
  cold for a *personal* assistant. Dark theme needs `.streamlit/config.toml`.
- **Link:** Excalidraw frame "B — command console".

### Option C – "Focused Chat-First" (minimal, chat is the whole screen)

Consumer-grade. Chat is centred and nearly full-bleed like Claude/ChatGPT; the other screens
hide behind a slim top segmented control; onboarding is a full-screen modal wizard. Sources and
the confirmation card appear as compact `st.popover` / cards under the relevant message.

**Chat**
```
            ┌──────────────────────────────────────────────┐
            │  🤖 Copilot        [Chat] Today  Docs  ⚙      │
            │                                              │
            │   you  summarise my ml lecture pdf           │
            │                                              │
            │   🤖   The lecture covers gradient… ▌        │
            │        [▸ 2 sources]   qwen2.5 · 1.4s · 212t │
            │        ┌ Confirm: open Spotify [Approve][Deny]│
            │                                              │
            │        [ Message Copilot…            ] [🎤][➤]│
            └──────────────────────────────────────────────┘
                 model: qwen2.5:7b   ·   ● ollama up
```
**Onboarding** — centred modal wizard, one step per card, big friendly buttons.
**Today** — a single "brief" card first, details below. **Documents / Settings** — simple centred forms.

- **Pros:** the chat feels the best of the three; least intimidating; strong mid-term demo
  "wow"; popover sources keep the transcript clean.
- **Cons:** top-tab nav is less discoverable than a sidebar; status line at the bottom is easy
  to miss; secondary screens feel like afterthoughts; segmented-control nav is a small custom
  pattern on 1.32 (we'd fake it with `st.tabs` or buttons, not native pages).

### Option D – "Two-pane Workspace" *(considered, not fully drawn)*

Documents/context pinned on the left, chat on the right — a research-workbench split. Great for
"ask about this file" flows, but Streamlit has no true resizable panes (fixed `st.columns`
only), both panes get cramped at laptop width, and it buries Today/Settings. Rejected early as
too costly for the mid-term; revisit for the end-term Traces work.

## 4. Comparison

| Criterion (weight) | A Sidebar | B Console | C Chat-first | D Two-pane |
|---|:--:|:--:|:--:|:--:|
| Native in Streamlit 1.32 | ●●● | ●○○ | ●●○ | ●○○ |
| Chat feel | ●●○ | ●●○ | ●●● | ●●○ |
| Shows RAG / confirm / metrics | ●●○ | ●●● | ●●○ | ●●○ |
| Readable under failure | ●●● | ●●○ | ●●○ | ●●○ |
| Low build cost | ●●● | ●○○ | ●●○ | ●○○ |
| Personal-desktop feel | ●●○ | ●○○ | ●●● | ●●○ |

(●●● strong · ●●○ ok · ●○○ weak)

## 5. Test results

Not a benchmark spike — the "test" was a 30-minute Streamlit paper-prototype of each shell to
confirm what is actually native in **1.32.2** (the pinned version):

- `pages/` directory multipage is available; `st.navigation`/`st.Page` are **not** (they land in
  1.36). So the shell must use the classic `app/main.py` + `app/pages/*.py` convention.
- `st.chat_message`, `st.chat_input`, `st.write_stream`, `st.popover`, `st.expander`, `st.columns`,
  `st.status` are all available → Options A and C are fully buildable with stock components.
- A right-hand drawer (Option B) is only a `st.columns([3,1])` split; it does not collapse on
  narrow widths and reflows below the chat, which looked broken at <1100px.
- Dark/dense theming requires `.streamlit/config.toml`; no per-page theming in 1.32.

## 6. Recommendation

**Build the shell from Option A (Sidebar Classic), and fold in Option C's chat polish.**

Rationale:

- A maps 1:1 onto Streamlit's native `pages/` + sidebar, which is exactly what U-01 / COP-35
  asks for (`app/main.py` + `app/pages/`: Chat, Today, Documents, Settings). Lowest build cost
  with the mid-term demo close.
- Nav + model + Ollama status are always on screen (criteria 1, 4), and each screen is an
  independent page file — so Chat (COP-46), Documents (COP-47) and Settings (COP-48) can land as
  separate, reviewable PRs on top of the shell.
- We take Option C's **chat ergonomics** inside A's frame: `st.chat_message` bubbles,
  `st.write_stream` token streaming, a `st.popover`/`st.expander` **Sources** chip under the
  answer, and a one-line `st.caption` metrics line `model · TTFT · total · tokens`. The
  Approve/Deny confirmation card is an inline `st.container` with two buttons.

What we lose: Option B's always-on observability strip and tool-trace drawer. We don't need it for
the mid-term, and the per-answer metrics line + the end-term **Traces** screen cover it. Keep B's
drawer idea on file for Traces.

## 7. Decision

- **Decided:** **Option A + Option C chat polish**, on **5 Nov 2026**, at the Sprint 4 carry-over
  review. Present: Preeyas (SM), Gayatri, Megh, Anton.
- **Vote:** A+C = 3 (Preeyas, Gayatri, Anton) · B = 1 (Megh, for the telemetry) · C-alone = 0.
  Megh's telemetry concern is parked for the end-term Traces screen rather than the mid-term shell.
- **Reason:** cheapest path that is fully native in 1.32, keeps chat front-and-centre, and splits
  cleanly into page-level PRs for the rest of Sprint 4.
- **Follow-up tickets:** COP-35 (app shell from this decision), COP-46 (Chat page), COP-47
  (Documents page), COP-48 (Settings page). Onboarding wizard and Traces are end-term.
