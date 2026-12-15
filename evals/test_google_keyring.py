"""COP-106: Google tokens in the keyring, and Gmail and Calendar copies covered by export, erase, disconnect."""
import json
from datetime import datetime

import pytest

from core.integrations import google_auth
from core.integrations.gmail_inbox import GmailInbox, delete_local_copy as delete_mail
from core.integrations.google_calendar import GoogleCalendar, delete_local_copy as delete_calendar
from core.privacy import subject
from core.workspace.models import Event, Person
from core.workspace.store import WorkspaceStore


class FakeKeyring:
    def __init__(self):
        self.items = {}

    def get_password(self, service, name):
        return self.items.get((service, name))

    def set_password(self, service, name, value):
        self.items[(service, name)] = value

    def delete_password(self, service, name):
        del self.items[(service, name)]


@pytest.fixture
def keyring_fake():
    fake = FakeKeyring()
    google_auth.set_backend(fake)
    yield fake
    google_auth.set_backend(None)


@pytest.fixture(autouse=True)
def clean_hooks():
    subject.clear_hooks()
    yield
    subject.clear_hooks()


def test_save_goes_to_keyring_not_disk(keyring_fake, tmp_path):
    f = tmp_path / "token.json"
    google_auth.save("gmail", f, '{"refresh_token": "r"}')
    assert not f.exists()
    assert google_auth.load("gmail", f) == '{"refresh_token": "r"}'
    assert google_auth.exists("gmail", f)


def test_old_token_file_moves_into_keyring_once(keyring_fake, tmp_path):
    f = tmp_path / "token.json"
    f.write_text('{"refresh_token": "old"}')
    assert google_auth.load("calendar", f) == '{"refresh_token": "old"}'
    assert not f.exists()
    assert keyring_fake.items[(google_auth.SERVICE, "calendar")] == '{"refresh_token": "old"}'


def test_without_a_keyring_the_file_still_works(tmp_path):
    google_auth.set_backend(None)
    import core.integrations.google_auth as ga
    orig = ga._keyring
    ga._keyring = lambda: None
    try:
        f = tmp_path / "t.json"
        ga.save("gmail", f, "x")
        assert f.read_text() == "x" and ga.load("gmail", f) == "x"
        ga.delete("gmail", f)
        assert not ga.exists("gmail", f)
    finally:
        ga._keyring = orig


def test_revoke_sends_the_refresh_token_and_delete_removes_it(keyring_fake, tmp_path):
    f = tmp_path / "t.json"
    google_auth.save("gmail", f, json.dumps({"refresh_token": "RT", "token": "AT"}))
    sent = []

    class R:
        status_code = 200

    def post(url, params=None, timeout=None):
        sent.append((url, params))
        return R()

    assert google_auth.revoke("gmail", f, post=post)
    assert sent == [(google_auth.REVOKE_URL, {"token": "RT"})]
    google_auth.delete("gmail", f)
    assert not google_auth.exists("gmail", f)


def test_revoke_failure_is_not_fatal(keyring_fake, tmp_path):
    f = tmp_path / "t.json"
    google_auth.save("gmail", f, json.dumps({"token": "AT"}))

    def post(*a, **k):
        raise OSError("offline")

    assert google_auth.revoke("gmail", f, post=post) is False


@pytest.fixture
def workspace(tmp_path):
    store = WorkspaceStore(str(tmp_path / "w.db"))
    ev = store.create_event(Event(title="Rao wedding", event_date="2026-12-20"))
    return store, ev


def _mail(store, gid, sender, event_id=None, body=""):
    with store._get_connection() as conn:
        conn.execute("INSERT INTO emails (gmail_id, thread_id, inbound, sender, subject, received_utc, body, event_id)"
                     " VALUES (?, ?, 1, ?, 's', '2026-12-01T00:00:00+00:00', ?, ?)", (gid, gid, sender, body, event_id))


def _entry(store, gid, title, event_id=None):
    with store._get_connection() as conn:
        conn.execute("INSERT INTO cal_entries (google_id, title, start_utc, end_utc, event_id, synced_at)"
                     " VALUES (?, ?, '2026-12-20T10:00:00+00:00', '2026-12-20T11:00:00+00:00', ?, 'x')",
                     (gid, title, event_id))


def _count(store, table):
    with store._get_connection() as conn:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


def test_hooks_register_when_the_connectors_are_created(workspace):
    store, _ = workspace
    GmailInbox(store)
    GoogleCalendar(store)
    assert {h.name for h in subject.list_hooks()} == {"gmail", "google_calendar"}


def test_person_export_and_erase_cover_mail_and_calendar(workspace):
    store, ev = workspace
    GmailInbox(store)
    GoogleCalendar(store)
    _mail(store, "m1", "asha@example.com")
    _mail(store, "m2", "vendor@example.com", body="cc asha@example.com please")
    _mail(store, "m3", "other@example.com")
    _entry(store, "c1", "Call with Asha Rao")
    _entry(store, "c2", "Venue walk")
    asha = Person(name="Asha Rao", email="asha@example.com")

    hooks = {h.name: h for h in subject.list_hooks()}
    assert {m["gmail_id"] for m in hooks["gmail"].export_person(asha)["emails"]} == {"m1", "m2"}
    assert [e["google_id"] for e in hooks["google_calendar"].export_person(asha)["entries"]] == ["c1"]

    assert hooks["gmail"].erase_person(asha) == {"emails_deleted": 2}
    assert hooks["google_calendar"].erase_person(asha) == {"calendar_entries_deleted": 1}
    assert _count(store, "emails") == 1 and _count(store, "cal_entries") == 1


def test_person_without_email_matches_no_mail(workspace):
    store, _ = workspace
    GmailInbox(store)
    _mail(store, "m1", "x@example.com", body="anything")
    hook = [h for h in subject.list_hooks() if h.name == "gmail"][0]
    assert hook.erase_person(Person(name="No Email")) == {"emails_deleted": 0}
    assert _count(store, "emails") == 1


def test_event_scope(workspace):
    store, ev = workspace
    GmailInbox(store)
    GoogleCalendar(store)
    _mail(store, "m1", "a@example.com", event_id=ev.id)
    _mail(store, "m2", "b@example.com")
    _entry(store, "c1", "Rao wedding", event_id=ev.id)
    hooks = {h.name: h for h in subject.list_hooks()}
    assert len(hooks["gmail"].export_event(ev.id)["emails"]) == 1
    hooks["gmail"].erase_event(ev.id)
    hooks["google_calendar"].erase_event(ev.id)
    assert _count(store, "emails") == 1 and _count(store, "cal_entries") == 0


def test_disconnect_deletes_every_local_copy(workspace):
    store, _ = workspace
    GmailInbox(store)
    GoogleCalendar(store)
    _mail(store, "m1", "a@example.com")
    _entry(store, "c1", "x")
    assert delete_mail(store) == 1 and delete_calendar(store) == 1
    assert _count(store, "emails") == 0 and _count(store, "cal_entries") == 0


def test_disconnect_before_any_sync_is_harmless(tmp_path):
    store = WorkspaceStore(str(tmp_path / "fresh.db"))
    assert delete_mail(store) == 0 and delete_calendar(store) == 0
