"""COP-75: does the saved Google refresh token still work? Reads no mail or calendar data and
prints no secret. Run from the repository root: python docs/research/r8_token_check.py
"""
from datetime import datetime
from pathlib import Path

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

TOKEN = Path("data/google/token.json")  # written once at consent, so its mtime is the consent time

age = datetime.now() - datetime.fromtimestamp(TOKEN.stat().st_mtime)
try:
    Credentials.from_authorized_user_file(str(TOKEN)).refresh(Request())
    print(f"OK: refresh token still works {age.days} d {age.seconds // 3600} h after consent.")
except RefreshError as e:
    print(f"EXPIRED or revoked {age.days} d {age.seconds // 3600} h after consent: {e}")
