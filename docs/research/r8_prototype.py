"""R8 / COP-54 prototype: today's Google Calendar events and the last 10 Gmail subjects.

Uses plain REST through google-auth (no google-api-python-client: its google-api-core needs
protobuf >= 6, which conflicts with Streamlit 1.32's protobuf < 5).
Setup: docs/research/R8-google-calendar-gmail.md section 5.
    pip install google-auth-oauthlib        (pulls in google-auth and requests)
    put the Desktop OAuth client JSON at data/google/client_secret.json
Run:  python docs/research/r8_prototype.py   (opens the browser once for consent)
"""
from datetime import datetime, time, timedelta
from pathlib import Path

from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly",
          "https://www.googleapis.com/auth/gmail.readonly"]
DIR = Path(__file__).resolve().parents[2] / "data" / "google"  # git-ignored
CLIENT, TOKEN = DIR / "client_secret.json", DIR / "token.json"
CAL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"


def credentials() -> Credentials:
    creds = Credentials.from_authorized_user_file(TOKEN, SCOPES) if TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())  # invalid_grant here = the 7-day Testing-mode limit
    elif not creds or not creds.valid:
        creds = InstalledAppFlow.from_client_secrets_file(CLIENT, SCOPES).run_local_server(port=0)
    DIR.mkdir(parents=True, exist_ok=True)
    TOKEN.write_text(creds.to_json())
    return creds


def main() -> None:
    http = AuthorizedSession(credentials())
    start = datetime.combine(datetime.now().date(), time.min).astimezone()
    params = {"timeMin": start.isoformat(), "timeMax": (start + timedelta(days=1)).isoformat(),
              "singleEvents": "true", "orderBy": "startTime"}
    events = http.get(CAL, params=params).json().get("items", [])
    print(f"Today ({start:%a %d %b}): {len(events)} events")
    for e in events:
        when = e["start"].get("dateTime", "")[11:16] or "all day"
        print(f"  {when:>7}  {e.get('summary', '(no title)')}")

    ids = http.get(GMAIL, params={"maxResults": 10}).json().get("messages", [])
    print("Last 10 email subjects:")
    for m in ids:
        msg = http.get(f"{GMAIL}/{m['id']}", params={"format": "metadata",
                                                     "metadataHeaders": "Subject"}).json()
        subject = next((h["value"] for h in msg["payload"]["headers"] if h["name"] == "Subject"), "")
        print(f"  - {subject or '(no subject)'}")


if __name__ == "__main__":
    main()
