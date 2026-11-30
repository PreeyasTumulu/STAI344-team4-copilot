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

Preeyas did this on 30 Nov 2026, so the `bicholia-dev` project already exists. Teammates skip to
Part 2. The screen names below match the Cloud Console as of November 2026, where the old
"OAuth consent screen" is now called **Google Auth Platform**.

1. Open [Google Cloud Console](https://console.cloud.google.com/) with your Google account and
   create a project named `bicholia-dev`. Check that it is selected in the project picker at the
   top left before each step below.
2. **Enable the two APIs.** Open each page and click **Enable**. If the button says **Manage**,
   that API is already on.
   - [Google Calendar API](https://console.cloud.google.com/apis/library/calendar-json.googleapis.com?project=bicholia-dev)
   - [Gmail API](https://console.cloud.google.com/apis/library/gmail.googleapis.com?project=bicholia-dev)
3. **Google Auth Platform → Get started** ([link](https://console.cloud.google.com/auth/overview?project=bicholia-dev)):
   1. App name `Bicholia (dev)`, and your email as the support email.
   2. Audience **External**.
   3. Your email as the contact address, tick the agreement, and click **Create**.
      Google shows "OAuth configuration created".
4. **Google Auth Platform → Data access → Add or remove scopes.** At the bottom of the panel, under
   **Manually add scopes**, paste these three lines, click **Add to table**, then **Update**, then
   **Save** at the bottom of the page:

   ```
   https://www.googleapis.com/auth/calendar.readonly
   https://www.googleapis.com/auth/calendar.events
   https://www.googleapis.com/auth/gmail.readonly
   ```

   Google marks Gmail as a restricted scope. That is fine while the app is in Testing.
5. **Google Auth Platform → Audience:**
   - Leave **Publishing status** on **Testing**. Don't click "Publish app".
   - Under **Test users**, click **Add users**, add the Google accounts of all four team
     members, and save.
6. **Google Auth Platform → Clients → Create client:**
   - Application type: **Desktop app**. "Web application" will not work.
   - Name: `bicholia-desktop`.
   - **Untick "Use this client for an AI-powered agent".** Bicholia signs in like a normal desktop
     app, and we have only tested that.
   - Click **Create**. The note says settings can take five minutes to a few hours to apply, so
     if the first sign-in fails straight away, wait and try again.
7. Click **Download JSON** in the popup. If you closed it, open the client from the **Clients**
   list and use the download icon. The file is called something like
   `client_secret_1234…apps.googleusercontent.com.json`.
8. Send the file to each teammate in a **private** message, not a channel.

To add someone later, go to **Google Auth Platform → Audience → Test users → Add users**. In
Testing mode, only listed test users can sign in.

## Part 2 – Connect on your own laptop (every member, ~3 minutes)

1. Save the file you received into the project as:

   ```
   data/google/client_secret.json
   ```

   Create the `google` folder if it is not there, and rename the file to exactly `client_secret.json`.
   The script will not find it under Google's long download name.

2. Install the one extra package into the project venv:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install google-auth-oauthlib
   ```

   Don't install `google-api-python-client`. It upgrades `protobuf` and breaks Streamlit 1.32
   (see R8 §5.1).

3. Run the test script. Until #43 is merged it lives on the `COP-54-r8-google-calendar-gmail`
   branch, so check that branch out first.

   ```powershell
   .\.venv\Scripts\python.exe docs\research\r8_prototype.py
   ```

4. Your browser opens a Google sign-in page.
   1. Pick the account that is on the test-user list.
   2. Google shows **"Google hasn't verified this app"** and says you have been given access to an
      app that is being tested. This is expected for our dev app: click **Continue**, not "Back to
      safety". (Older versions of this screen hid the button behind **Advanced → Go to Bicholia
      (dev) (unsafe)**.) Don't follow the "the developer" link; it only opens a Google help page.
   3. Tick **both** the Calendar and Gmail boxes and click **Continue**. If you leave one unticked,
      that half of the script fails.
   4. The browser says "The authentication flow has completed", and you can close the tab.
5. Back in the terminal you should see today's events and the subjects of your last 10 emails.
   Bicholia saved your token in `data/google/token.json`, so the next run will not open the browser.
6. Tick your name in the loopback row of R8 §5.1 (or tell Preeyas): it worked on your laptop.

## If something goes wrong

| What you see | Why | Fix |
|---|---|---|
| `FileNotFoundError … client_secret.json` | The file is missing or still has Google's long download name | Check step 1 of Part 2: exact path and name |
| `Error 403: access_denied` in the browser | Your account is not a test user | Ask the project owner to add you (end of Part 1) |
| `Error 400: redirect_uri_mismatch` | The client is "Web application", not "Desktop app" | Owner creates a Desktop app client (Part 1, step 6) |
| `insufficient permissions` / 403 from Calendar or Gmail | You left a permission box unticked | Delete `data/google/token.json`, run again, tick both boxes |
| The terminal still shows "Please visit this URL…" | The sign-in in the browser is not finished | Finish the browser steps, or open the printed URL again |
| `invalid_grant` after about a week | Testing-mode tokens expire after 7 days | Delete `data/google/token.json` and run again |
| The browser does not open | No default browser, or it is blocked | Copy the URL printed in the terminal into your browser |
| `ModuleNotFoundError: google_auth_oauthlib` | Package missing | Part 2, step 2 |

## Disconnecting

Delete `data/google/token.json`, then remove access at
[myaccount.google.com/permissions](https://myaccount.google.com/permissions) → *Bicholia (dev)* →
**Remove access**.
