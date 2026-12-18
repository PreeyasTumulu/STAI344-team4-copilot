"""The demo dataset (COP-119): complete enough for the demo, and nobody real in it."""
import re

import pytest

from core.integrations.gmail_inbox import GmailInbox
from scripts.seed_demo import TABLES, contracts, seed_demo


@pytest.fixture(scope="module")
def store(tmp_path_factory):
    return seed_demo(tmp_path_factory.mktemp("demo"), documents=False)


def text_values(store):
    with store._get_connection() as conn:
        for table in TABLES + ("emails",):
            for row in conn.execute(f"SELECT * FROM {table}").fetchall():
                for column in row.keys():
                    if column != "id" and not column.endswith("_id") and isinstance(row[column], str):
                        yield column, row[column]
    for _, _, _, text in contracts():
        yield "contract", text


def test_no_real_names_addresses_or_numbers(store):
    for column, value in text_values(store):
        assert not re.search(r"Joseph|Radhik|Aqeel|Fairmont|Oberoi|gmail|outlook", value, re.I), (column, value)
        for domain in re.findall(r"@([\w.-]+)", value):
            assert domain.rstrip(".").endswith("example.com"), (column, value)
        if column in ("phone", "guardian_contact") and value.startswith("+"):
            assert value.startswith("+91 90000 "), value


def test_each_event_has_what_the_demo_needs(store):
    events = store.list_events()
    assert len(events) == 3 and len(contracts()) == 3
    for event in events:
        assert store.list_assignments(event_id=event.id), event.title
        assert store.list_payments(event.id), event.title
        assert store.list_timeline_items(event.id), event.title
        assert {c[1] for c in contracts()} >= {event.id}


def test_two_minors_with_guardians_and_emails_waiting(store):
    minors = [p for p in store.list_people() if p.is_minor]
    assert len(minors) == 2 and all(p.guardian_id and p.guardian_name for p in minors)
    assert len(GmailInbox(store).needs_reply()) >= 5


def test_it_never_writes_over_a_workspace(tmp_path):
    seed_demo(tmp_path, documents=False)
    with pytest.raises(FileExistsError):
        seed_demo(tmp_path, documents=False)
