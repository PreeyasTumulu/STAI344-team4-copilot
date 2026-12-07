# R8 – Google Calendar and Gmail access for a local app

| | |
|---|---|
| **Ticket** | COP-54 (re-scoped from the S4 R8 "Calendar access" spike) |
| **Owner** | Preeyas |
| **Timebox** | 6 hours |
| **Date** | 30 Nov 2026 |
| **Status** | Draft: research and prototype written; live run and the 7-day token check pending |

## 1. Question

How does Bicholia, a desktop app on the planner's laptop, **read and write Google Calendar** and
**read Gmail**, without a server of ours in between? Background: [R13 §4](R13-local-first-architecture.md#4-google-calendar-and-gmail).

The ticket asks four things:

1. Does an OAuth "Desktop app" client with a loopback redirect work on all four laptops?
2. Which scopes, and what does an unverified app allow in Testing vs Production (100 users,
   7-day refresh tokens)?
3. What are the fallbacks: the calendar's secret .ics link, and Gmail over IMAP?
4. Where do tokens live: the OS keyring or `data/`?

## 2. Criteria

In order of importance:

1. **Local-first:** data goes straight from Google to the laptop. No third-party relay (R13 L1–L2).
2. **Covers what F8 and F10 need:** read the calendar, create holds (COP-55), read vendor email (COP-56).
3. **Setup a planner can do once:** a few clicks, no terminal after the first install.
4. **Stays connected:** no weekly reconnect if we can avoid it.
5. **Least privilege:** the narrowest scope per feature; each feature switched on separately.
6. **Goes through the egress gate:** plain HTTPS calls we can route and log (COP-61).
7. **Small dependency footprint:** must not clash with the current stack (Streamlit 1.32 → 1.67).

## 3. Options

### Option A – Google APIs with an OAuth "Desktop app" client (loopback redirect)
- **What it is:** one Google Cloud project for the team, with the Calendar API and Gmail API
  turned on and an OAuth client of type *Desktop app*. On first use, `InstalledAppFlow.run_local_server(port=0)`
  opens the browser, starts a one-shot server on `http://localhost:<free port>`, and catches the
  redirect with the code. That code is exchanged for an access token and a refresh token. The old
  copy-paste ("out-of-band") flow was retired, so loopback is Google's supported desktop path.
- **Pros:** read and write; the official, documented path; the planner only clicks "Allow"; works
  offline from the local copy after each sync; scopes are fine-grained.
- **Cons:**
  - Needs a Google Cloud project and a consent screen.
  - Gmail scopes are *restricted*, so users see an "unverified app" warning.
  - In **Testing** mode refresh tokens expire after **7 days**.
- **Link:** [Calendar Python quickstart](https://developers.google.com/workspace/calendar/quickstart/python), [OAuth 2.0 overview](https://developers.google.com/identity/protocols/oauth2)

### Option B – The calendar's secret address in iCal format (.ics)
- **What it is:** each Google Calendar has a private iCal link (Settings → the calendar →
  *Integrate calendar* → *Secret address in iCal format*). Bicholia downloads it on a timer and parses it.
- **Pros:** no Google Cloud project, no OAuth, no warning screen; the link can be reset if it leaks.
- **Cons:**
  - Read-only, so no holds (COP-55 needs write).
  - Anyone with the link can read the calendar, and it must be stored like a password.
  - A Workspace admin can hide the option.
  - Refresh is slow (Google caches the feed).
- **Link:** [Google Calendar Help – Sync your calendar with computer programs](https://support.google.com/calendar/answer/37648)

### Option C – Gmail over IMAP with an app password
- **What it is:** `imaplib` to `imap.gmail.com:993`, logging in with a 16-character app password
  (needs 2-Step Verification on).
- **Pros:** no Google Cloud project or consent screen; stdlib only.
- **Cons:**
  - The app password opens the **whole mailbox** (read, delete, send through SMTP); no scope.
  - It is a long-lived secret.
  - Google pushes away from it: plain passwords stopped working for IMAP in 2022 (personal) and
    2025 (Workspace).
  - Workspace admins can block IMAP.
  - Calendar is not covered.
- **Link:** [Gmail IMAP settings (2026)](https://skymigrate.com/gmail-imap-settings/), [Mailmeteor – app passwords](https://mailmeteor.com/blog/gmail-smtp-settings)

### Option D – A third-party sync service (Nylas, Cronofy and similar)
- **What it is:** a company that holds the Google connection and gives us one API for calendar and mail.
- **Pros:** they handle verification and token refresh; also covers Outlook.
- **Cons:** client email and calendar pass through another company's servers (against R13 L1–L2);
  paid; needs an account and API keys.
- **Verdict:** rejected on the local-first rule.

### Option E – Manual export and import (Google Takeout / "Export calendar")
- **What it is:** the planner exports `.ics` and `.mbox` files now and then, and Bicholia imports them.
- **Pros:** nothing connects to Google at all; works in strict-local mode.
- **Cons:** always stale; manual; Takeout exports are large and slow; no writing back.
- **Verdict:** only as the strict-local fallback (F9 import), not for daily use.

## 4. Comparison

| Criterion | A. OAuth Desktop | B. Secret .ics | C. IMAP + app password | D. Sync service | E. Manual export |
|---|---|---|---|---|---|
| Local-first (no relay) | ✓ | ✓ | ✓ | ✗ | ✓ |
| Calendar read | ✓ | ✓ | – | ✓ | ✓ (stale) |
| Calendar write (holds) | ✓ | ✗ | – | ✓ | ✗ |
| Gmail read | ✓ | – | ✓ | ✓ | ✓ (stale) |
| Least privilege | ✓ per-feature scopes | ~ read-only link | ✗ whole mailbox | ~ | ✓ |
| Planner setup | Click "Allow" (+ warning) | Paste a link | Make an app password | Sign up | Export by hand |
| Stays connected | 7 days in Testing; see §5.3 for Production | ✓ until reset | ✓ until revoked | ✓ | – |
| Through the egress gate | ✓ plain HTTPS | ✓ | ~ IMAP, not HTTP | ✓ | n/a |
| Cost | Free | Free | Free | Paid | Free |

## 5. Test results

### 5.1 Prototype

[`r8_prototype.py`](r8_prototype.py) has 47 lines of code. It does Option A end to end: loopback
consent, token cached in `data/google/token.json`, then today's events from the primary calendar
and the subjects of the last 10 messages. It asks only for `calendar.readonly` and `gmail.readonly`.

**Dependency finding:** the first version used `google-api-python-client`. Its current
`google-api-core` 2.44 requires `protobuf >= 6.33.5`, and Streamlit 1.32.2 requires
`protobuf < 5`. Installing it broke the venv (`pip check`). The prototype now calls the REST
endpoints through `google.auth.transport.requests.AuthorizedSession`. It needs only
`google-auth-oauthlib` (google-auth 2.63, google-auth-oauthlib 1.5), and `pip check` is clean.
This also suits the egress gate: every call is a plain `requests` call to a known host.

| Check | Result |
|---|---|
| Installs into the project venv without conflicts | ✓ (`pip check`: no broken requirements) |
| Test suite after install | ✓ 159 passed, 1 skipped |
| Runs up to the consent step without credentials | ✓ fails cleanly on the missing `data/google/client_secret.json` |
| Live run on one member's account (today's events + 10 subjects) | ✓ 30 Nov 2026, Preeyas's laptop, client in **Testing** mode |
| Loopback consent on each laptop | Preeyas ☑ · Gayatri ☐ · Megh ☐ · Anton ☐ (all four added as test users on 30 Nov) |

### 5.2 Setup for the live run (once per team, about 10 minutes)

Step-by-step for every member, with fixes for common errors: [docs/google-setup.md](../google-setup.md).

1. In Google Cloud Console, create the project `bicholia-dev`.
2. Enable the **Google Calendar API** and the **Gmail API**.
3. On the **OAuth consent screen**:
   - User type **External**, app name "Bicholia (dev)".
   - Add the 4 team accounts as **test users**.
   - Add the scopes `calendar.readonly`, `calendar.events` and `gmail.readonly`.
4. Under **Credentials**, create an OAuth client ID of type **Desktop app** and download the JSON
   to `data/google/client_secret.json` (git-ignored). A desktop client secret is not treated as
   confidential by Google, but we still keep it out of git.
5. Run `pip install google-auth-oauthlib`, then `python docs/research/r8_prototype.py`. Click
   through the "Google hasn't verified this app" screen (*Advanced → Go to Bicholia (dev)*) and allow.

### 5.3 Testing vs Production, and the 7-day token

- **Testing** (external user type): Google's documented rule is that refresh tokens expire after
  **7 days**, unless the only scopes are basic profile/email/openid. Our scopes are not, so in
  Testing every member reconnects weekly. The prototype shows this as `invalid_grant` on refresh.
- **Production, unverified:**
  - Refresh tokens then follow the normal rules: they last until revoked, until unused for about
    6 months, or until the user holds too many tokens for the client (the oldest is dropped).
  - The app stays limited to **100 users**, and the consent screen keeps the unverified-app warning.
  - Google's verification FAQ says apps in development or for personal use don't need verification
    until they launch to the public. Restricted Gmail scopes still count against the 100-user cap.
- **What we still have to see ourselves:** whether an *unverified* Production app with a
  *restricted* scope (`gmail.readonly`) keeps its refresh token past 7 days. Community reports
  disagree. Plan:
  - put `bicholia-dev` in Production on the day of the live run;
  - re-run the prototype 8 days later without re-consenting;
  - record the result here and in COP-55.

#### Token check (COP-75)

Consent was given on 30 Nov 2026 at 12:37 IST with the client in **Testing** mode.
Run [`r8_token_check.py`](r8_token_check.py) to repeat the check.

| When | Age | Result |
|---|---|---|
| 7 Dec 2026, 11:27 IST | 6 days 23 h | Refresh worked. **Not conclusive**: the 7 days end at 12:37 IST |
| _after 7 Dec, 12:37 IST_ | 7 days + | _to be recorded_ |

The Production-mode half of the plan above has not been run: the client is still in Testing.

### 5.4 Where tokens live

| Option | Pros | Cons |
|---|---|---|
| `data/google/token.json` (prototype) | Simple, same place as all user data (R13 L2), no new dependency | Plain text on disk; included in any backup or sync of `data/` |
| OS keyring (`keyring`: Windows Credential Manager, macOS Keychain) | Encrypted at rest under the user's login; survives deleting `data/` | One more dependency; behaves differently per OS; headless Linux needs a backend |

The refresh token is the real secret: it grants mail access until revoked. The client JSON is not.

## 6. Recommendation

1. **Option A** for both Calendar and Gmail, through **plain REST with `google-auth`** (no
   `google-api-python-client`, because of the protobuf conflict). All calls go through the egress
   gate as the `data_api` class (COP-61).
2. **Scopes, asked only when the planner turns the feature on:**
   - Calendar: `calendar.events` (read and create holds; COP-55).
   - Gmail: `gmail.readonly` (COP-56).
   - These are two separate consent steps in Settings.
3. **Publishing status:** Production, unverified, with the 4 team accounts and demo accounts well
   under 100 users. If the 8-day check in §5.3 fails, stay in Testing for the demo. The UI then shows
   a "Reconnect Google" banner on `invalid_grant`.
4. **Tokens:**
   - Refresh token in the **OS keyring** through `keyring`.
   - Fall back to `data/google/token.json` when no keyring backend exists.
   - The client JSON goes in `data/google/`.
   - "Disconnect" in Settings deletes the token and calls Google's revoke endpoint.
5. **Fallbacks:**
   - **B (secret .ics)** as a read-only calendar option when OAuth is blocked, for example by a
     Workspace admin.
   - **E (manual import)** for strict-local mode.
   - **C (IMAP)** is not recommended: an app password gives access to the whole mailbox, against least privilege.

What we lose:
- The unverified-app warning stays on the consent screen. Verification needs a security
  assessment for restricted scopes, which is out of scope this term.
- Outlook/Microsoft 365 is not covered (D would have covered it). Microsoft Graph can be its own spike later.

## 7. Decision (filled in after the team discussion)

- **Decided:** _option_ on _date_ by _who was present_
- **Reason:**

**Proposal to agree or change** (it describes what is on `main` today, it is not yet a team decision):

| Question | Proposal | Why |
|---|---|---|
| Access method | Option A, plain REST with `google-auth` | Built and merged in COP-55 and COP-56 |
| Testing or Production | Stay in **Testing** until the end-term | Five known accounts, and reconnecting once before the demo is enough |
| Gmail restricted scope | Unverified app, team accounts only, `gmail.readonly` | Verification needs a security assessment, out of scope this term |
| IMAP fallback | No | An app password opens the whole mailbox |
| Token storage | `data/google/` for now; OS keyring later | The keyring in §6 is not implemented |
- **Follow-up tickets:** COP-55 (Calendar sync and holds), COP-56 (Gmail vendor inbox), COP-61 (egress gate: `data_api` class)

## Sources

- [Google – Using OAuth 2.0 to access Google APIs](https://developers.google.com/identity/protocols/oauth2) (7-day refresh token in Testing)
- [Google Calendar API – Python quickstart](https://developers.google.com/workspace/calendar/quickstart/python)
- [Google Cloud – OAuth verification FAQ](https://support.google.com/cloud/answer/13463817)
- [Google Cloud – Unverified apps](https://support.google.com/cloud/answer/7454865) (100-user cap)
- [Google Health API – Set up Google Cloud and OAuth](https://developers.google.com/health/setup) (Production tokens; unverified cap)
- [Google Workspace Admin – Third-party apps and Gmail data](https://support.google.com/a/answer/9352843)
- [Google Calendar Help – Sync your calendar with computer programs](https://support.google.com/calendar/answer/37648) (secret iCal address)
- [Google Ads API forum – Refresh token expires in 7 days](https://groups.google.com/g/adwords-api/c/Z_kihrf6VCE)
- [n8n community – OAuth credentials that expire quietly in Testing mode](https://community.n8n.io/t/oauth-credentials-that-expire-quietly-google-testing-mode/330669)
- [Nango – Google OAuth invalid_grant explained](https://nango.dev/blog/google-oauth-invalid-grant-token-has-been-expired-or-revoked/)
- [Mailmeteor – Gmail SMTP/IMAP settings and app passwords (2026)](https://mailmeteor.com/blog/gmail-smtp-settings)
- [SkyMigrate – Gmail IMAP settings (2026)](https://skymigrate.com/gmail-imap-settings/)
