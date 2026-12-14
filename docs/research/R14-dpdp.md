# R14 – DPDP Act 2023: each duty mapped to a Bicholia feature

| | |
|---|---|
| **Ticket** | COP-94 |
| **Owner** | Megh |
| **Timebox** | 4 hours (actual: 3.5 hours) |
| **Date** | 12 Dec 2026, status updated 13 Dec |
| **Status** | Draft, for the team to confirm at the S7 review (Mon 14 Dec) |

> The "R14" number was used for the frontend spike (`R14-frontend-revamp.md`, COP-66). The
> Sprint 7 tickets refer to this note as R14, so it keeps the number. PRD §9 lists both.

## 1. Question

Bicholia keeps clients', guests' and vendor contacts' personal data on the planner's laptop.
Which duties of the Digital Personal Data Protection Act 2023 (DPDP) apply, who carries each
one, and which feature or ticket covers it? Every other Sprint 7 DPDP ticket (COP-95 to COP-109)
points to the table in section 3.

## 2. Framing: who is who

| DPDP role | In Bicholia | Why |
|---|---|---|
| **Data Principal** | The planner's clients, their guests, vendor contact people | The people the data is about. Some guests may be children (s9). |
| **Data Fiduciary** | **The planner** (or their small firm) | The planner decides why and how the data is processed: to run the event. |
| **Data Processor** | Cloud AI (Groq, OpenRouter) and Google (Calendar, Gmail), **only when the planner allows them** | They process on the planner's behalf. Every call goes through the egress gate (COP-61) and the audit log. |
| **The team / Bicholia** | Not a fiduciary or a processor | Bicholia is local software. It runs on the planner's laptop, and the team never receives, hosts or sees the data. There is no Bicholia server. |

What follows from that framing:

- **Bicholia can't be "compliant" by itself.** The planner is the one who must comply. Our job is
  to make the legal duties easy, or automatic: give the planner the tools (notice, consent
  register, export, erase, retention, breach runbook) and make the safe choice the default.
- **Local-first is the strongest control we have.** With cloud AI off (the default) and strict
  local mode available, the only processor is Google, and only if the planner connects it.
- **A processor needs a contract (s8(2)).** For cloud AI the planner accepts the provider's terms
  when adding an API key. We should say so in Settings and minimise what is sent (COP-96), not
  claim the contract duty disappears.

## 3. Duty-by-duty mapping

Status as of 13 Dec 2026. **Done** = merged on `main`. **S7** = ticket in the current sprint.
**Gap** = no ticket yet; proposed for Sprint 8.

| Section | Duty (short) | Bicholia feature | Ticket | Owner | Status |
|---|---|---|---|---|---|
| s4 | Process only for a lawful purpose, with consent or a legitimate use | Event workspace is per event and per purpose; the people register records the basis for each person | COP-100 | Gayatri | S7 |
| s5 | Notice before or at consent: what data, why, how to withdraw, how to complain | Client privacy notice generator (English and Hindi) in onboarding | COP-109 | Anton | Done |
| s6(1)–(3) | Consent is free, specific, informed, unambiguous; limited to what is needed | Consent fields in the people register; data minimisation before any cloud call | COP-100, COP-96 | Gayatri, Megh | S7 |
| s6(4)–(6) | Withdrawal as easy as giving consent; processing stops after withdrawal | Withdraw button in the register; withdrawn people are erased (COP-101) and redacted from cloud calls | COP-100, COP-101, COP-108 | Gayatri, Anton | S7 (#84, #85 in review); UI in S8 |
| s6(7)–(9) | Consent managers (optional) | Not used. A solo planner collects consent directly. Revisit if a consent-manager platform becomes common (Rule 4, from 13 Nov 2026). | – | – | Decided: not needed |
| s7 | Legitimate uses without consent (e.g. a vendor contact who gave their details for the job) | Register field "basis: consent / legitimate use (s7(a))" | COP-100 | Gayatri | S7 |
| s8(1) | Fiduciary stays responsible for processors' processing | Egress gate: nothing leaves without consent; audit log of every call | COP-61, COP-83 | Megh | Done |
| s8(2) | Processors only under a valid contract | Settings note: adding a cloud API key means accepting that provider's terms; Google consent screen on connect | COP-108 (note), COP-104 | Anton, Preeyas | S7 |
| s8(3) | Accuracy when data is used for a decision or shared | Extraction shows the source email next to each value; planner edits in the workspace | COP-56 | Preeyas | Done |
| s8(4)–(5) | Technical and organisational measures; reasonable security safeguards | Local data folder; passcode for phone access; Streamlit and Ollama on localhost; Google tokens in the OS keyring; untrusted-text wrapping and hidden-text removal | COP-86, COP-106, COP-63 | Megh, Preeyas | Done (COP-86, COP-63); S7 (COP-106) |
| s8(6) | Breach notice to the Board and each affected person | Breach-response runbook and notice templates | COP-98 | Megh | Done |
| s8(7) | Erase when the purpose is served or consent is withdrawn, and have processors erase | Retention setting and auto-delete N days after the event; erase per person and per event | COP-97, COP-101 | Megh, Gayatri | Per event: Done. Per person: S7 (#85 in review) |
| s8(8) | Purpose "no longer served" after the prescribed time without contact | Same retention setting (default 90 days after the event) | COP-97 | Megh | Done |
| s8(9)–(10) | Publish a contact for questions; effective grievance redressal | Planner's grievance contact captured in onboarding and printed on the notice | COP-109 | Anton | Done |
| s8(11) | Keep logs, but only what is needed | Egress log keeps hosts only, no content; trace query text is cleared after N days, egress-log lines after 1 year (Rules: 1-year log retention) | COP-97 | Megh | Done |
| s9(1) | Verifiable parental consent before processing a child's data | "Minor" flag on a person; the planner records the guardian's consent | COP-100 | Gayatri | S7 |
| s9(3) | No tracking, behavioural monitoring or targeted ads at children | Bicholia does none of these. Minors' records are never sent to a cloud model, even redacted. | COP-96 | Megh | S7 |
| s11 | Right to a summary of one's data and who it was shared with | Export per person: workspace rows, documents, plus the egress lines for that person's events | COP-101 | Gayatri | S7 |
| s12 | Right to correction, completion, updating and erasure | Edit in the workspace pages; erase per person | COP-101, COP-108 | Gayatri, Anton | S7 (#85 in review); UI in S8 |
| s13 | Grievance redressal by the fiduciary, before going to the Board | Grievance contact on the notice; runbook section on answering requests | COP-109, COP-98 | Anton, Megh | Done |
| s14 | Right to nominate someone to act on death or incapacity | Register field "nominee" (free text) | – | Gayatri | **Gap**: proposed S8 ticket |
| s16 | Transfers outside India allowed unless the country is restricted by notification | Groq and OpenRouter serve from the US. No country is restricted yet. Redact before sending (COP-96); show the provider's country in the privacy prompt | COP-96 | Megh | S7 (redaction); **Gap**: country label, S8 |
| Google copies | Gmail and Calendar data synced to the laptop are personal data too | Covered by export, erase and disconnect | COP-106 | Preeyas | Not started, proposed for S8 |

**Encryption at rest (s8(5)), our position (COP-112):** Bicholia does not encrypt its own database or files.
It relies on full-disk encryption (FileVault or BitLocker), because a key kept by the app would sit on the
same disk as the data. Settings shows whether disk encryption is on and warns when it is off.

**Gaps proposed for Sprint 8:** s14 nominee field; provider country in the privacy prompt (s16).

## 4. DPDP Rules 2025: timeline and what it means for us

The Rules were notified by MeitY on 13 Nov 2025, and their effect is phased:

| When | What takes effect | Effect on Bicholia |
|---|---|---|
| 13 Nov 2025 | Definitions; the Data Protection Board (Rules 1, 2, 17–21) | None directly |
| 13 Nov 2026 | Consent-manager registration (Rule 4) | Optional; not used (s6 row above) |
| 13 May 2027 | Most duties: notice (Rule 3), security safeguards (Rule 6), breach intimation (Rule 7), retention and erasure (Rule 8), contact details (Rule 9), children (Rule 10), rights (Rule 14), transfers (Rule 15), among Rules 3, 5–16, 22, 23 | **The duties Sprint 7 builds for.** A planner using Bicholia today is ahead of the deadline. |

Details that shaped the tickets:

- **Breach (Rule 7):** tell each affected person without delay, in plain language: what happened,
  the likely consequences, what was done, what they can do, and a contact. Tell the Board without
  delay, then send a **detailed report within 72 hours** of becoming aware (the Board can extend).
  → COP-98 templates.
- **Logs (Rule 6, Seventh Schedule):** keep personal data, traffic data and logs of processing for
  **at least one year** for investigation. → COP-97 keeps egress-log lines for 1 year, not N days.
- **Erasure notice (Rule 8):** for the large platform classes in the Third Schedule, warn the person
  48 hours before erasure. A solo planner isn't in those classes, so we don't send the warning.
  COP-97 does log every clean-up.
- **Children (Rule 10):** verifiable consent from a parent or guardian. For a planner this is the
  guardian's signature or message on file. COP-100 stores that it was given, not an ID document.
- **Transfers (Rule 15, s16):** allowed unless the Central Government restricts a country. No list
  has been published, so Groq and OpenRouter (US) are allowed today. We still minimise.
- **Penalties (Schedule to the Act):** up to ₹250 crore for failing to take reasonable security
  safeguards; up to ₹200 crore each for a missed breach notice or a breach of the children's duties.
  For a solo planner the realistic risk is the Board's order and reputation, but the numbers show
  which duties the law treats as most serious: security, breach, children.

**Caveat:** this note is not legal advice. The rule numbers and dates come from MeitY/PIB and
secondary commentary (below). Check them against the Gazette text before quoting a rule number
in the viva.

## 5. Recommendation

1. Keep the framing in section 2: **the planner is the fiduciary, Bicholia is the planner's tool,
   cloud AI and Google are processors behind the gate.** It is accurate and it explains why
   local-first is a compliance feature, not just a privacy preference.
2. Build the Sprint 7 tickets in this order, because each depends on the one before it:
   people register (COP-100) → export and erase (COP-101) → retention (COP-97) and
   the privacy centre UI (COP-108). Redaction (COP-96) and the breach runbook (COP-98) don't
   depend on the others.
3. Add the two Sprint 8 gaps (s14 nominee, s16 provider country) to the backlog.

### How we say it in the viva

> "Bicholia is **designed for DPDP compliance, not certified**. Under the Act the planner is the
> Data Fiduciary, and Bicholia is software they run on their own laptop. We never receive their
> clients' data. We mapped every duty in sections 4 to 16 to a feature (R14). Consent and notice
> come from the people register and the notice generator. Export, erase and retention cover the
> rights and the erasure duty. The breach runbook covers the 72-hour report. Cloud AI and Google
> are processors behind an egress gate that asks first, redacts names and numbers, never sends a
> child's record, and logs every call. Most duties apply from May 2027. Bicholia already supports
> them, so a planner using it today is ahead of the deadline."

## 6. Sources

- Digital Personal Data Protection Act 2023 (Act 22 of 2023), MeitY.
- PIB/MeitY explanatory note on the DPDP Rules 2025:
  https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf
- Taxmann, "India's DPDP Act and Rules 2025: timeline, obligations, enforcement":
  https://www.taxmann.com/post/blog/analysis-indias-dpdp-act-and-rules/
- India Briefing, "DPDP Rules 2025 notified":
  https://www.india-briefing.com/news/dpdp-rules-2025-india-data-protection-law-compliance-40769.html/
- Mondaq, "Digital Personal Data Protection Rules 2025 notified":
  https://www.mondaq.com/india/data-protection/1708164/digital-personal-data-protection-rules-2025-notified
- SCC Online, "DPDP Rules 2025: key highlights":
  https://www.scconline.com/blog/post/2025/12/26/digital-personal-data-protection-rules-2025-key-highlights/

## 7. Decision (filled in after the team discussion)

- **Decided:** _pending: S7 review, Mon 14 Dec_
- **Reason:**
- **Follow-up tickets:** COP-95 to COP-109 (S7); s14 nominee (COP-126) and s16 country label (COP-127)
