# R12 – Target user: the solo and small-team event planner

| | |
|---|---|
| **Ticket** | COP-53 |
| **Owner** | Preeyas |
| **Timebox** | 6 hours |
| **Date** | 22 Nov 2026 |
| **Status** | Decided (Sprint 5 planning, 23 Nov 2026) |

## 1. Question

At the mid-term demo the faculty said our copilot had no specific target user. A "personal
copilot for everyone" is hard to evaluate and hard to make better. The team had already talked
about event planners. This spike answers four questions:

1. Who exactly is the user?
2. What does their day and their work actually look like?
3. Where do they lose time, and which parts can a **local** AI help with?
4. Which of the code we already have can we reuse?

## 2. Who the user is

**Primary user: an independent or small-team event planner** (1 to 5 people). They plan
weddings, private parties and small corporate events, and run several events at the same time,
each with its own client, budget and team of vendors.

Persona used in the mock-ups and the eval set (made up, not a real person):

> **Riya, 29, runs "Riya Celebrations" with one assistant.** She has 6 events on the go: two
> weddings, a 40th birthday, a product launch, a school reunion and a corporate offsite. She
> works from a laptop in her flat and from her phone at venues. Her tools today are Gmail,
> Google Calendar, WhatsApp groups (one per event), a big Google Sheet of vendors, a folder per
> client with contracts and quotes, and a notes app. Contracts and client budgets are
> confidential, and some clients are well known, so she does not want their details going into
> a public chatbot.

**Not the user (this term):** large agencies and venues with sales teams and ticketing, and
couples planning their own wedding. These need multi-user servers, ticketing and payments,
which go against the local-first rule.

**Why this user fits a local copilot:**

- They own a lot of **private, structured data** (clients, budgets, contracts, vendor rates)
  that they do not want in a cloud AI.
- Their work is **many small lookups and updates** ("who's doing the flowers?", "what do I owe
  this week?", "move the DJ call to 4 pm"), which suits a small local model with tools much
  better than long open-ended writing.
- They already live in **Google Calendar and Gmail**, so one connection covers most of their
  inputs.
- They work on the **laptop and the phone**, which gives us a clear, testable requirement.

## 3. A planner's day

From planner surveys and "day in the life" write-ups (mostly corporate and wedding planners; no
source covered solo planners specifically, so this mix is our best reconstruction). A Cvent
survey of planners describes days full of meetings, project management, budgeting and "fire
drills", and one source puts a single event at five to ten vendors.

| Time | What Riya does | Pain | Where Bicholia helps |
|---|---|---|---|
| 08:00 | Checks calendar, email and WhatsApp across 6 events | Information is in 4 places; easy to miss a vendor reply | **Morning brief**: today's meetings, payments due, vendors waiting on her, event countdowns, in one screen, from local data |
| 09:00 | Replies to vendors, chases quotes | Has to remember which email belongs to which event | **Inbox triage**: local model files each vendor email under an event and vendor, marks "needs reply" |
| 10:30 | Client call about the budget | Has to find the latest numbers fast | **Ask in chat**: "how much of the Mehta budget is committed?" answered from the local store |
| 12:00 | Venue visit (phone only) | Notes end up scattered | **Quick capture on the phone**: "note for Mehta wedding: stage needs 2 extra power points" |
| 14:00 | Books a caterer, gets a contract PDF | Contract terms are buried in PDFs | **Per-event documents**: "what's the cancellation clause in the caterer contract?" with page citation |
| 16:00 | Updates the run of show for a weekend event | Timeline lives in a spreadsheet, vendors need their call times | **Event timeline** with vendor call times; ask Bicholia to draft the vendor version |
| 18:00 | Pays deposits, updates the sheet | Easy to lose track of deposits and balances | **Payments widget**: due in 7 days, overdue, paid; reminders on the calendar |
| Night | Thinks of things to do | Tasks spread across notes and memory | **Tasks** per event, created by voice or text, with confirmation |

## 4. The event lifecycle

Planner checklists (HoneyBook, Zola, WeddingWire templates and an event-management textbook)
agree on the same shape. The textbook lists seven phases: research, design, coordination, legal,
confirmation and details, implementation, and wrap-up. Wedding templates group the same work by
time: 12+ months, 9 to 6 months, 6 to 3 months, the final month and the final week.

| Phase | Typical work | Data Bicholia must hold |
|---|---|---|
| Inquiry | First call, date and budget check | Client, event type, date, guest count, budget |
| Proposal and booking | Quote, contract, deposit | Documents, payment schedule |
| Vendor sourcing | Ask for quotes, compare, book | Vendors, assignments, quotes, status |
| Planning | Design, logistics, guest list | Tasks, notes, documents |
| Final month | Final payments, confirmations, run of show sent to vendors (often 2 weeks before) | Payments, timeline, vendor call times |
| Event day | Run of show, problems on the day | Timeline, vendor contacts (phone) |
| Wrap-up | Final invoices, reviews, vendor ratings | Payments, vendor rating and notes |

**Vendor assignment status** used throughout the product (as built in COP-57):
`inquiry → quoted → contracted → confirmed → completed` (+ `cancelled`). Deposits and balances
are separate payment rows on the assignment (`pending`, `paid`, `overdue`, `cancelled`), so
"deposit paid" means the first payment row is `paid`.

## 5. Pain points, ranked for a local copilot

| # | Pain | Evidence | Fit for local AI | Bicholia feature |
|---|---|---|---|---|
| 1 | Information spread across email, calendar, chat and sheets | Indian planner write-ups describe "15+ Excel sheets and 8 WhatsApp groups"; Western write-ups describe Excel plus email chains. Both are vendor marketing, so treat the numbers as anecdotal | High: lookups over local data | One local workspace + chat over it |
| 2 | Vendor coordination: who is booked, who replied, who is waiting | Named as a core challenge in every planning guide we read | High: classification and extraction | Vendor directory, assignments, inbox triage |
| 3 | Payments and deadlines slipping | Checklists tie final payments and confirmations to the last month | High: structured data + reminders | Payments widget, calendar holds |
| 4 | Finding facts inside contracts and quotes | Planners keep a folder of PDFs per client | High: RAG we already built (COP-41) | Per-event documents with citations |
| 5 | Run of show and vendor call times | Templates send the timeline to vendors 2 weeks out; one source warns run-of-show tools are not "event-time aware" | Medium | Event timeline (stretch for end-term) |
| 6 | Writing many similar emails | Planner pain, but it needs good writing | Medium: small models write worse | Draft replies shown as text (no sending this term) |

## 6. What competitors do (and do not do)

| Tool | Strength | Gap for our user |
|---|---|---|
| HoneyBook, Aisle Planner, Planning Pod | CRM, contracts, invoices, timelines, run-of-show templates | Cloud only; AI features send client data to their servers; subscription |
| Smartsheet, Monday, ClickUp, Asana templates | Flexible boards and timelines | Generic. One review calls Monday a "supplemental tracker" without deep event logistics |
| Google Sheets + WhatsApp | Free, everyone knows it | No structure, no reminders, nothing connects |
| ChatGPT / Gemini | Good writing and Q&A | Data leaves the device; no memory of vendors and events unless pasted in |

**Our angle:** the only planner assistant where **the client data and the AI both stay on your
own laptop**, and which still connects to the Google Calendar and Gmail you already use.

## 7. Customisation the planner needs

From the persona and the lifecycle above, these must be user-editable (Settings, stored locally):

- **Event types and their default checklists** (wedding, birthday, corporate, launch…), each with
  its own phases and default tasks.
- **Vendor categories and custom fields** (caterer: per-plate price, veg/non-veg; decor: theme;
  DJ: equipment list).
- **Dashboard widgets**: show, hide and reorder.
- **Theme**: light/dark and an accent colour (planners care about the look; it is also their
  brand when they share screens with clients).
- **Currency, time zone and working hours** (the brief respects them).
- **Privacy level**: strict local (no external calls at all), ask every time (default), or
  remembered per provider.
- **Assistant name and tone** (the default is "Bicholia").

## 8. Reuse of what we have built

| Existing work | Reuse in Bicholia |
|---|---|
| COP-41 RAG ingestion + SQLite vector store | Per-event documents (add `event_id` metadata) |
| COP-34 LangGraph + Pydantic AI agent, ACTION confirmation interrupt | All workspace tools; the same interrupt shows the privacy consent prompt |
| COP-38 / COP-7 cloud providers and fallback | Kept, but off by default and behind the egress gate |
| COP-42 health check, TTFT, metrics line | Unchanged; shown in chat and the morning brief |
| COP-33 eval harness | New planner eval set plugs into `run_evals.py` |
| COP-46/47/48 Streamlit pages | Kept as the fallback UI until the new frontend reaches parity |
| COP-36 voice spike (R9) | Voice quick capture on the phone (end-term stretch) |
| COP-40 web tools spike (R7) | Weather for outdoor events in the brief (public web, no user data) |

## 9. Recommendation

Adopt the **solo and small-team event planner** as Bicholia's single target user. Build the
workspace (events, vendors, assignments, tasks, payments) as the core, with chat as the way to
use it, and connect Google Calendar and Gmail through one privacy gate. Product changes are in
[PRD v0.2](../PRD.md); the technical design is in
[R13](R13-local-first-architecture.md).

## 10. Decision

- **Decided:** adopted as written at Sprint 5 planning, Mon 23 Nov 2026 (Preeyas, Gayatri, Megh,
  Anton).
- **Outcome:** the solo and small-team event planner is Bicholia's single target user. The PRD
  moved to v0.2 and Sprint 5 (COP-52..COP-70) was planned around it.
- **Follow-up:** the assignment and payment statuses in §4 were aligned with the COP-57 data
  model on 30 Nov.

## Sources

Most sources are vendor blogs and marketing pages, so we use them for patterns, not numbers.

- [Cvent – A day in the life of an event planner (survey results)](https://www.cvent.com/en/blog/events/a-day-in-the-life-of-an-event-planner-survey-results)
- [Kennesaw State – Top event planning challenges](https://cpe.kennesaw.edu/blog/2024/11/25/event-planning-challenges-and-solutions/)
- [HoneyBook – Wedding planner checklist](https://www.honeybook.com/blog/wedding-planner-checklist)
- [Zola – Wedding planning timeline](https://www.zola.com/blog/wedding-planning/timeline/)
- [Bliss and Bone – Wedding planning checklist](https://blissandbone.com/resources/wedding-planning-checklist)
- [Taylor & Francis – The seven phases of wedding timelines](https://www.taylorfrancis.com/books/9780080471471/chapters/10.4324/9780080471471-20)
- [The Digital Project Manager – Best event project management software](https://thedigitalprojectmanager.com/tools/best-event-project-management-software/)
- [Ticket Fairy – HoneyBook alternatives](https://www.ticketfairy.com/compare/event-management/honeybook-alternatives) (competitor's own page)
- [RichAutomate – WhatsApp for wedding planners in India, 2026](https://richautomate.in/blog/whatsapp-wedding-planner-event-management-india-2026) (vendor marketing)
- [Happyfares – Tools for Indian wedding planners, 2026](https://happyfares.in/blog/best-flight-booking-apps-wedding-planners-india-2026/) (vendor marketing)
