# Connecting Bicholia to Google Calendar and Gmail

Bicholia reads your Google Calendar and Gmail straight from Google onto your laptop. Google
needs to know which app is asking, so you need one small file first: the **OAuth client file**.
Background and the reasons for this setup are in
[R8](research/R8-google-calendar-gmail.md).

## What the "OAuth client file" is

- A small JSON file that Google gives us. It says "this request comes from the app *Bicholia (dev)*".
- It is **not** your password and holds none of your email or calendar data.
- When you run Bicholia the first time, your browser opens and you click **Allow**. Google then
  gives Bicholia a token for *your* account. That token is the real secret, and it stays on your laptop.
- The team shares **one** client file. Each person still signs in with their own Google account.

Never commit the file or paste it into Jira, Teams channels or PRs. It lives in `data/google/`,
which git ignores.

---

## Part 1 – Set up the Google project (one person, once, ~10 minutes)

Done by Preeyas for the team. Skip to Part 2 if the project already exists.

1. Open [Google Cloud Console](https://console.cloud.google.com/) with your Google account and
   create a project named `bicholia-dev`.
2. **APIs & Services → Library:** enable **Google Calendar API** and **Gmail API**.
3. **APIs & Services → OAuth consent screen:**
   1. User type **External**.
   2. App name `Bicholia (dev)`, plus your email as support and developer contact.
   3. **Scopes:** add `.../auth/calendar.readonly`, `.../auth/calendar.events` and `.../auth/gmail.readonly`.
   4. **Test users:** add the Google accounts of all four team members.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID:**
   - Application type: **Desktop app**. "Web application" will not work.
   - Name: `bicholia-desktop`.
5. Click **Download JSON**. The file is called something like
   `client_secret_1234…apps.googleusercontent.com.json`.
6. Send the file to each teammate in a **private** message, not a channel.

To add someone later, go to **OAuth consent screen → Test users → Add users**. In Testing mode,
only listed test users can sign in.

## Part 2 – Connect on your own laptop (every member, ~3 minutes)

1. Save the file you received into the project as:

   ```
   data/google/client_secret.json
   ```

   Create the `google` folder if it is not there, and rename the file to exactly `client_secret.json`.

2. Install the one extra package into the project venv:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install google-auth-oauthlib
   ```

   Don't install `google-api-python-client`. It upgrades `protobuf` and breaks Streamlit 1.32
   (see R8 §5.1).

3. Run the test script:

   ```powershell
   .\.venv\Scripts\python.exe docs\research\r8_prototype.py
   ```

4. Your browser opens a Google sign-in page.
   1. Pick your account.
   2. Google shows **"Google hasn't verified this app"**. This is expected for our dev app: click
      **Advanced → Go to Bicholia (dev) (unsafe)**.
   3. Tick the calendar and Gmail permissions and click **Continue**.
   4. The browser says the flow is complete, and you can close the tab.
5. Back in the terminal you should see today's events and the subjects of your last 10 emails.
   Bicholia saved your token in `data/google/token.json`, so the next run will not open the browser.
6. Tick your name in the loopback row of R8 §5.1 (or tell Preeyas): it worked on your laptop.

## If something goes wrong

| What you see | Why | Fix |
|---|---|---|
| `FileNotFoundError … client_secret.json` | The file is missing or has a different name | Check step 1 of Part 2: exact path and name |
| `Error 403: access_denied` in the browser | Your account is not a test user | Ask the project owner to add you (end of Part 1) |
| `Error 400: redirect_uri_mismatch` | The client is "Web application", not "Desktop app" | Owner creates a Desktop app client (Part 1, step 4) |
| `invalid_grant` after about a week | Testing-mode tokens expire after 7 days | Delete `data/google/token.json` and run again |
| The browser does not open | No default browser, or it is blocked | Copy the URL printed in the terminal into your browser |
| `ModuleNotFoundError: google_auth_oauthlib` | Package missing | Part 2, step 2 |

## Disconnecting

Delete `data/google/token.json`, then remove access at
[myaccount.google.com/permissions](https://myaccount.google.com/permissions) → *Bicholia (dev)* →
**Remove access**.
