# Breach response: what to do if your clients' data may have leaked

For the planner using Bicholia. Under the DPDP Act 2023 **you** are the Data Fiduciary for your
clients', guests' and vendors' personal data, so the duty to report a breach (section 8(6)) is
yours. Bicholia keeps that data on your laptop, so most breaches start with the laptop, the
`data/` folder or the phone link. Mapping of all duties: [R14 DPDP](research/R14-dpdp.md).
Ticket: COP-98.

> This runbook is not legal advice. When in doubt, report: a breach notice you didn't need costs
> little; a missed one is the most serious kind of failure under the Act (up to ₹200 crore).

## 1. What counts as a breach

A personal data breach is any unauthorised processing, or accidental disclosure, access,
alteration, loss or destruction of personal data that compromises its confidentiality, integrity
or availability (s2(u)). For Bicholia that means:

| Situation | Breach? | Why |
|---|---|---|
| **Laptop stolen or lost** | **Yes**, unless the disk is encrypted (FileVault / BitLocker) **and** the laptop was locked | `data/` holds the workspace, documents, synced Gmail and Calendar, and the Google token |
| **`data/` folder leaked**: copied to a USB stick, cloud drive, shared folder or a Git repo, or sent by email | **Yes** | It is all of your clients' data in readable SQLite and JSON files |
| **Phone link exposed**: the Tailscale address and passcode shared, the passcode guessed, or a phone left unlocked and logged in | **Yes**, if someone else may have opened it | Anyone with the page can read every event |
| **`.env` leaked** (API keys, passcode) | Not by itself a personal data breach, but **treat it as one** until you know no data was read | The passcode opens the phone link; cloud keys can be abused |
| **Google account compromised** | **Yes**, for Gmail and Calendar data | Google is a processor; Bicholia's token also gives access |
| **Data sent to a cloud AI model by mistake** (you clicked *Allow* on the wrong question) | Usually **no**: you chose to send it, and it went to a processor | Check the egress log; if the contents were a child's record or very sensitive, treat it as one |
| **Laptop broke, data lost, no backup** | **Yes** (loss of availability) | Clients can't get their data back |

## 2. First steps (in the first hour)

Do these in order. They stop the leak first, then keep the evidence.

1. **Revoke the Google access.**
   - Settings → Connections → **Disconnect Calendar** and **Disconnect Gmail**.
   - Then remove the app at [myaccount.google.com/permissions](https://myaccount.google.com/permissions)
     → *Bicholia* → *Remove access*. This kills the token even on a stolen laptop.
   - If the Google account itself may be compromised, change its password and sign out all sessions.
2. **Change the phone passcode.** Set a new `BICHOLIA_PASSCODE` (at least 6 characters) in `.env`
   and restart Bicholia. Every phone must enter the new one. If you don't need the phone, leave it
   empty: phone access is then off. Also remove unknown devices from your Tailscale admin page.
3. **Rotate the cloud AI keys** (`GROQ_API_KEY`, `OPENROUTER_API_KEY`) in the provider's dashboard
   if `.env` may have leaked.
4. **Check the egress log** to see what left the laptop, when, and to whom:
   - Settings → **Egress audit log**, or the **Traces** page (answers and outside calls, by event
     and connector).
   - The file is `data/egress_log.jsonl`. Each line shows time, destination, purpose, event and
     size. It holds no message content.
   - Look for calls you don't remember, strange times, or destinations you never allowed.
5. **Switch to strict local mode** until you understand what happened: Settings → Account →
   **Re-run setup wizard** → Privacy → **Local only**. Then nothing can leave the laptop.
6. **Write down what you know**, with times: when it happened, when you found out, which events
   and people are affected, and what you did. The 72-hour clock (section 3) starts from when
   **you became aware**.
7. **Keep the evidence.** Don't delete `data/egress_log.jsonl` or `data/traces.db`. Copy them
   somewhere safe. Retention (COP-97) keeps egress-log lines for one year for this reason.

**Stolen laptop extra:** use Find My Mac / Find My Device to lock and, if needed, wipe it.
Report it to the police; you will want the complaint number for the Board report.

## 3. Who to tell, and when

| Who | When | How |
|---|---|---|
| **Each affected person** (clients, guests, vendor contacts in the affected events) | **Without delay**, as soon as you know who | Template B, by email or WhatsApp, in the language you use with them |
| **Data Protection Board of India** | **Without delay**: a short intimation | Template A, part 1, through the Board's online portal |
| **Data Protection Board of India** | **Within 72 hours** of becoming aware: the detailed report (the Board can extend this) | Template A, part 2 |

To find the affected people, filter by event in the people register (COP-100). Use the **export**
for each event (COP-101) to see exactly which data was there.

## 4. Template A: intimation and report to the Data Protection Board

**Part 1, intimation (send without delay)**

```
Subject: Personal data breach intimation – <your business name>

Data Fiduciary: <your name / business name>, <address>, <email>, <phone>
Date and time the breach happened (or was discovered): <dd Mon yyyy, hh:mm>
Location: <where it happened, e.g. "parking area, Phoenix Mall, Pune">
Description: <e.g. "A laptop holding my event-planning records was stolen from my car.">
Nature and extent: <what kind of data: names, phone numbers, emails, addresses, payment details,
  guest lists; roughly how many people; whether children's data is included>
Likely impact on the people affected: <e.g. "unwanted contact, possible fraud using phone numbers">
Steps taken so far: <revoked Google access, changed passcode, police complaint no. ...>
Contact for this matter: <name, email, phone>
```

**Part 2, detailed report (within 72 hours)**

```
Subject: Personal data breach – detailed report – <your business name>

1. Updated description of the breach, with facts and timeline:
   - <time> happened / <time> discovered / <time> each action taken
2. Broad facts on the events, circumstances and reasons that led to the breach:
   <e.g. "The laptop was not encrypted." / "The data folder was synced to a shared drive.">
3. Measures taken or proposed to reduce the risk:
   <e.g. Google access revoked, passcode changed, disk encryption turned on, shared link deleted>
4. Findings about the person who caused the breach, if known:
5. Remedial measures to stop it happening again:
   <e.g. FileVault on, strict local mode on, retention set to 90 days>
6. Report on the intimations sent to affected people:
   <number of people told, date, channel; copy of the notice attached>
7. Contact for this matter: <name, email, phone>
```

## 5. Template B: notice to each affected person

English:

```
Subject: Important: your personal information may have been exposed

Dear <name>,

I'm writing to tell you about a security incident that affects information I hold about you
for <event name>.

What happened: On <date> <short plain description, e.g. "my work laptop was stolen">. I found
out on <date>.

What information was involved: <e.g. your name, phone number, email address and the guest
list for the event>. <If true: "No bank or card details were stored.">

What it could mean for you: <e.g. you may receive unexpected calls or messages from people
pretending to be me or a vendor.>

What I have done: <e.g. revoked access to my Google account, reported the theft to the police,
informed the Data Protection Board of India.>

What you can do: <e.g. be careful with calls or messages asking for payments for the event;
check with me directly on <phone> before paying anyone.>

If you have any questions, or want a copy of the information I hold about you or want it
deleted, contact me at <email> / <phone>.

I'm sorry this happened.
<your name>, <business name>
```

Hindi:

```
विषय: ज़रूरी सूचना: आपकी व्यक्तिगत जानकारी उजागर हो सकती है

प्रिय <नाम>,

<इवेंट का नाम> के लिए मेरे पास रखी आपकी जानकारी से जुड़ी एक सुरक्षा घटना के बारे में आपको बताना चाहता/चाहती हूँ।

क्या हुआ: <तारीख> को <संक्षिप्त विवरण, जैसे "मेरा काम का लैपटॉप चोरी हो गया">। मुझे इसकी जानकारी <तारीख> को मिली।

कौन सी जानकारी शामिल है: <जैसे आपका नाम, फ़ोन नंबर, ईमेल और इवेंट की मेहमान सूची>। <अगर यह सच है: "बैंक या कार्ड की कोई जानकारी इसमें नहीं थी।">

आपके लिए इसका क्या मतलब हो सकता है: <जैसे मेरे या किसी वेंडर के नाम से अनचाहे कॉल या मैसेज आ सकते हैं>।

मैंने क्या किया है: <जैसे Google अकाउंट का एक्सेस हटाया, पुलिस में शिकायत की, भारत के डेटा संरक्षण बोर्ड को सूचित किया>।

आप क्या कर सकते हैं: <जैसे इवेंट के लिए भुगतान माँगने वाले कॉल या मैसेज से सावधान रहें; किसी को भी भुगतान करने से पहले मुझसे <फ़ोन> पर पुष्टि करें>।

कोई सवाल हो, या आप अपनी जानकारी की प्रति चाहते हैं या उसे हटवाना चाहते हैं, तो मुझसे <ईमेल> / <फ़ोन> पर संपर्क करें।

इस घटना के लिए मुझे खेद है।
<आपका नाम>, <व्यवसाय का नाम>
```

The Hindi template is a working translation; have a native speaker check it before you use it.

## 6. Where Settings shows the evidence

| Evidence | Where in Bicholia | File |
|---|---|---|
| Every call that left the laptop (time, destination, purpose, event, size, decision) | Settings → **Egress audit log**; **Traces** page | `data/egress_log.jsonl` |
| Which chat answer caused each outside call | **Traces** page (each egress line has a `trace_id`) | `data/traces.db` |
| Which destinations you allowed "Always" | Settings → Connections / privacy | `data/privacy.json` |
| Google connection state; Disconnect buttons | Settings → **Connections** | `data/google/token.json` (moving to the OS keyring, COP-106) |
| Privacy level (local only / ask / allow) | Settings → Account (change it with Re-run setup wizard) | `data/privacy.json`, profile |
| Who is in which event, with consent and minor flag | Settings → **Privacy centre** (COP-108, Sprint 8) | `data/bicholia.db` |
| What was deleted by retention, and when (no personal data in the log) | Settings → **Data retention** (COP-97) | `data/retention_log.jsonl` |

## 7. Prevent the next one

- Turn on disk encryption (FileVault on Mac, BitLocker or Device Encryption on Windows). With
  encryption on, a powered-off stolen laptop is usually **not** a breach.
- Never put `data/` in a synced or shared folder, and never commit it (it is in `.gitignore`).
- Keep phone access over Tailscale only (never Funnel), with a long passcode
  ([phone-access.md](phone-access.md)).
- Set retention (COP-97) so finished events don't stay on the laptop for years.
- Keep the privacy level on *ask* (or strict local). Use "Always" only for providers you trust.
