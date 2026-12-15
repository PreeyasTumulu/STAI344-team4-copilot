# Phone access (PRD M1, COP-65; security check COP-86)

The phone opens the Bicholia web page that runs on the laptop. Models, data and Google tokens stay
on the laptop. The phone only gets the rendered page, over Tailscale.

## Setup (once)

1. Install Tailscale on the laptop and the phone and sign in to the same tailnet.
2. In `.env` on the laptop, set a passcode of at least 6 characters:

   ```
   BICHOLIA_PASSCODE=choose-something-long
   ```

3. Start the app as usual: `streamlit run app/main.py`. `.streamlit/config.toml` makes it listen on
   `127.0.0.1:8501` only.
4. Share it on the tailnet:

   ```
   tailscale serve --bg 8501
   ```

   Open the `https://<laptop>.<tailnet>.ts.net` address it prints on the phone and enter the
   passcode.

**Never use `tailscale funnel`.** Funnel puts the app on the public internet. `serve` keeps it
inside your tailnet. Turn sharing off with `tailscale serve --https=443 off`.

**Voice input (COP-125) works on the phone through this `https://` address.** Browsers only open
the microphone on HTTPS pages or on `localhost`, so the mic in Chat also needs `serve`. The phone
records the clip and sends it to the laptop over the tailnet. The laptop turns it into text and the
clip goes no further.

Plain home Wi-Fi (`http://<laptop-ip>:8501`) no longer works, on purpose: the server only listens
on localhost. Use Tailscale on the home network too. It is free for personal use.

## How the passcode works

- `app/components/passcode.py`, called from `app/main.py` before the page navigation runs.
- A browser on the laptop itself (`http://localhost:8501`) never sees the passcode screen.
- Every other device must enter it once per browser session. A direct page URL
  (`/vendors`), a refresh and a second tab are new sessions, so each asks again.
- `tailscale serve` is a proxy on the laptop, so the phone's connection reaches Streamlit from
  `127.0.0.1` as well. A request only counts as the laptop when the socket is loopback, the
  `Host` header is `localhost`/`127.0.0.1`/`[::1]`, and there is no `X-Forwarded-For`,
  `Forwarded`, `X-Real-IP` or `Tailscale-User-*` header. Extra headers can only make a request
  look remote, so a client can't send headers to skip the screen.
- If `BICHOLIA_PASSCODE` is empty or shorter than 6 characters, other devices are refused with
  "Phone access is off" and never get a form.
- 5 wrong tries from one client lock it out for 5 minutes. The compare is constant-time.

Tests: `evals/test_passcode.py` (decision rule, lockout, the config address, and the app itself
through Streamlit `AppTest`).

## Security check, 8 Dec 2026 (COP-86)

Run on Megh's MacBook (macOS, Streamlit 1.68, Ollama app), on `main` at `0612690` plus this branch.

| # | Check | How | Before | After |
|---|---|---|---|---|
| 1 | Passcode screen exists | Code search, final report section 6 | **Missing.** No passcode at all, although the PRD and COP-65 asked for one | Added (`app/components/passcode.py`) |
| 2 | Streamlit address | `.streamlit/config.toml`, `lsof -iTCP:8501` | **No `server.address`**: listened on all interfaces, so anyone on the same Wi-Fi could open the app with no passcode | `127.0.0.1` only; `curl http://192.168.1.7:8501` from the LAN address is refused |
| 3 | Laptop skips the passcode | Browser on `http://localhost:8501` | n/a | Opens straight away |
| 4 | Proxied request (as `tailscale serve` sends it) needs the passcode | Playwright with `X-Forwarded-For` and `Tailscale-User-Login`, phone width 375 px | n/a | Passcode screen on `/vendors`; wrong code refused; right code unlocks |
| 5 | Refresh and a second tab | Same Playwright context: reload, new tab on `/settings` | n/a | Both ask again |
| 6 | Ollama on localhost only | `lsof -iTCP:11434`, `curl` from the LAN address | `127.0.0.1:11434`; LAN refused; `OLLAMA_HOST` unset | Unchanged (pass) |
| 7 | Serve, never Funnel | `docs/endterm/demo-script.md`, this file | Demo script already says "Never use Funnel" | Documented here as well |

Not checked: a real phone over a real tailnet (Tailscale isn't installed on this laptop). Anton
should run the demo dry run with it once (COP-89). Check 4 sends the same headers that
`tailscale serve` adds.

### Follow-ups

- If someone sets `OLLAMA_HOST=0.0.0.0` (it is a common tip online), Ollama becomes reachable
  from the LAN with no auth. Don't. Settings → Local models warns when that happens, and when
  `OLLAMA_BASE_URL` is not localhost (COP-92).
- The passcode is per server, not per user, and is kept in plain text in `.env`, the same as the
  API keys. That is acceptable for one planner and their own phone.
