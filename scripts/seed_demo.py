"""Demo dataset for Bicholia (COP-119): the workspace seed with made-up names, plus contracts,
vendor emails and a second minor.

Every person, business, address and phone number here is made up. Email addresses use the reserved
example.com domain and phone numbers the 90000 000xx block, so nothing can reach anyone real.

    python scripts/seed_demo.py          # into BICHOLIA_DATA_DIR, else data/demo

It refuses to write over an existing workspace. Indexing the contracts needs Ollama with
nomic-embed-text. Evals and tests keep using scripts/seed_workspace.py, which this builds on.
"""
import json
import os
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from core.integrations.gmail_inbox import EmailExtraction, GmailInbox
from core.workspace.models import ConsentSource, Payment, PaymentStatus, Person, PersonRole
from core.workspace.store import WorkspaceStore
from scripts.seed_workspace import seed_workspace

# The workspace seed names a few real businesses and people; the demo shows made-up ones.
RENAMES = [
    ("Stories by Joseph Radhik", "Stories by Ishaan Rao"), ("Joseph Radhik", "Ishaan Rao"),
    ("DJ Aqeel", "DJ Zubin"), ("Aqeel Ali", "Zubin Mistry"),
    ("Fairmont Palace", "Amber Haveli Palace"), ("Fairmont", "Amber Haveli"),
    ("The Oberoi Grand", "The Marine Grand"), ("Oberoi", "Marine Grand"),
]
TABLES = ("clients", "events", "vendors", "assignments", "tasks", "payments", "notes",
          "timeline_items", "people")


def fictionalise(store: WorkspaceStore) -> None:
    """Rename real names, and point every email and phone number at nobody."""
    phones: dict = {}

    def clean(column: str, value: str) -> str:
        for old, new in RENAMES:
            value = value.replace(old, new)
        if "@" in value:
            value = re.sub(r"([\w.+-]+)@([\w-]+)[\w.-]*",
                           lambda m: f"{m[1]}@example.com" if m[2] in ("gmail", "outlook", "example")
                           else f"{m[1]}@{m[2].replace('fairmontjaipur', 'amberhaveli').replace('oberoihotels', 'marinegrand').replace('josephradhik', 'ishaanrao').replace('djaqeel', 'djzubin')}.example.com",
                           value)
        if column in ("phone", "guardian_contact") and value.startswith("+91"):
            value = phones.setdefault(value, f"+91 90000 {len(phones) + 1:05d}")
        return value

    with store._get_connection() as conn:
        for table in TABLES:
            for row in conn.execute(f"SELECT * FROM {table}").fetchall():
                changed = {c: clean(c, row[c]) for c in row.keys()
                           if c != "id" and not c.endswith("_id") and isinstance(row[c], str)}
                changed = {c: v for c, v in changed.items() if v != row[c]}
                if changed:
                    sets = ", ".join(f"{c} = ?" for c in changed)
                    conn.execute(f"UPDATE {table} SET {sets} WHERE id = ?", [*changed.values(), row["id"]])


def add_demo_records(store: WorkspaceStore) -> None:
    today = date.today()
    store.create_payment(Payment(
        id="pay_kapoor_jazz_adv", assignment_id="asg_kapoor_music", event_id="evt_kapoor_50th", amount=55000.0,
        due_date=today + timedelta(days=3), status=PaymentStatus.PENDING, notes="50% advance for the jazz band"))
    given = datetime.now(timezone.utc) - timedelta(days=18)
    store.create_person(Person(
        id="per_guest_anaya", name="Anaya Mehta", role=PersonRole.GUEST, event_id="evt_mehta_wedding",
        is_minor=True, guardian_id="per_mehta_priya", guardian_name="Priya Mehta",
        guardian_contact="priya.mehta@example.com", purpose="Flower-girl outfit and children's meal",
        notice_given_at=given, notice_version="v1.0", consent_source=ConsentSource.FORM, consent_given_at=given,
        notes="Minor guest; guardian consent from Priya Mehta"))


# (vendor id, event id, days ago, subject, body, intent, amounts, due in days, needs reply)
EMAILS = [
    ("ven_royal_caterers", "evt_mehta_wedding", 1, "Final menu tasting",
     "Can you confirm Thursday 4 pm for the tasting? We need the headcount before that.", "question", [], None, True),
    ("ven_rosa_florals", "evt_mehta_wedding", 2, "Invoice: floral advance",
     "Please pay the advance of Rs 1,00,000 to hold the marigold and jasmine order.", "invoice", [100000], 7, True),
    ("ven_fairmont", "evt_mehta_wedding", 3, "Second instalment reminder",
     "A reminder that the second instalment of Rs 3,00,000 is due. Rooms are held until then.", "invoice", [300000], 10, False),
    ("ven_stories_photo", "evt_mehta_wedding", 5, "Shot list",
     "Could you send the family shot list and the baraat route?", "question", [], None, True),
    ("ven_gourmet_kraft", "evt_nexus_gala", 1, "Revised quote for the cocktail bar",
     "The revised total for dinner and cocktails is Rs 3,20,000. Does that work?", "quote", [320000], None, True),
    ("ven_oberoi", "evt_nexus_gala", 4, "Ballroom access confirmed",
     "Your AV team can load in from 3 pm. The LED wall is booked.", "confirmation", [], None, False),
    ("ven_lumiere_decor", "evt_nexus_gala", 6, "Stage lighting quote",
     "Our quote for stage lighting is Rs 85,000, valid for one week.", "quote", [85000], 6, True),
    ("ven_jazz_collective", "evt_kapoor_50th", 2, "Advance for 3 sets",
     "Please send the 50% advance of Rs 55,000 to confirm the band.", "invoice", [55000], 3, True),
    ("ven_glam_makeovers", "evt_kapoor_50th", 7, "Trial slot",
     "I have a trial slot free on Saturday morning. Shall I block it?", "question", [], None, True),
    ("ven_cinematic_motion", "evt_mehta_wedding", 8, "Trailer delivery",
     "The wedding trailer will be delivered 30 days after the reception.", "other", [], None, False),
]


def add_emails(store: WorkspaceStore) -> None:
    """Vendor emails as the Gmail sync would store them, already extracted, so "Vendors waiting on
    you" works with no Google account."""
    GmailInbox(store)  # creates the table
    now = datetime.now(timezone.utc)
    with store._get_connection() as conn:
        for n, (vendor_id, event_id, ago, subject, body, intent, amounts, due, reply) in enumerate(EMAILS, 1):
            sender = conn.execute("SELECT email FROM vendors WHERE id = ?", (vendor_id,)).fetchone()[0]
            extraction = EmailExtraction(
                intent=intent, event_id=event_id, amounts=amounts, needs_reply=reply, summary=body[:300],
                due_dates=[date.today() + timedelta(days=due)] if due is not None else [])
            conn.execute(
                "INSERT INTO emails (gmail_id, thread_id, vendor_id, inbound, sender, subject, received_utc, body,"
                " extraction, event_id, extracted_with) VALUES (?, ?, ?, 1, ?, ?, ?, ?, ?, ?, 'demo seed')",
                (f"demo-{n:02d}", f"demo-thread-{n:02d}", vendor_id, sender, subject,
                 (now - timedelta(days=ago)).isoformat(), body, extraction.model_dump_json(), event_id))


def contracts() -> list:
    """(file name, event id, vendor id, text) for the three demo contracts."""
    def day(n):
        return f"{date.today() + timedelta(days=n):%d %B %Y}"

    return [
        ("mehta_catering_contract.pdf", "evt_mehta_wedding", "ven_royal_caterers", f"""CATERING AGREEMENT
Mehta Royal Wedding, {day(45)}. Caterer: Royal Feast Catering. Client: Aarav and Priya Mehta.
Quoted total: INR 6,00,000 for 350 guests.
Payment schedule: 30% on signing, 50% by {day(31)}, 20% on the event morning.
Headcount: the final number is due 7 days before the event.
Cancellation clause: cancel up to 30 days before the event and the deposit is refunded less 10%.
Cancel within 30 days and the 30% deposit is kept. Cancel within 7 days and 80% of the total is due."""),
        ("nexus_venue_agreement.pdf", "evt_nexus_gala", "ven_oberoi", f"""BALLROOM HIRE AGREEMENT
Nexus AI Product Launch Gala, {day(20)}. Venue: The Marine Grand, Mumbai. Client: Nexus Innovations Ltd.
Contracted amount: INR 4,80,000, including AV screens and projector rig.
Access: load-in from 3 pm. Amplified music must stop by 11 pm.
Cancellation clause: 50% of the hire fee is due if cancelled within 14 days of the event."""),
        ("kapoor_jazz_quote.pdf", "evt_kapoor_50th", "ven_jazz_collective", f"""PERFORMANCE QUOTE
Sunita's Golden Jubilee Birthday, {day(12)}. Performers: Bombay Jazz Collective, 5 pieces.
Fee: INR 1,10,000 for three sets of 45 minutes. Advance: 50% (INR 55,000) by {day(3)}.
Overtime: INR 8,000 for each extra half hour. Rain plan: the band needs a covered deck."""),
    ]


def add_documents(data_dir: Path) -> None:
    """Writes the contracts inside the data folder and indexes them for document questions."""
    import pymupdf

    from core.rag.indexer import DocumentIndexer
    from core.rag.store import VectorStore

    folder = data_dir / "documents"
    folder.mkdir(parents=True, exist_ok=True)
    indexer = DocumentIndexer(store=VectorStore(str(data_dir / "vector_store.db")))
    for name, event_id, vendor_id, text in contracts():
        doc = pymupdf.open()
        doc.new_page().insert_textbox(pymupdf.Rect(50, 50, 545, 790), text, fontsize=11)
        doc.save(folder / name)
        doc.close()
        indexer.index_file(str(folder / name), event_id=event_id, vendor_id=vendor_id)


def seed_demo(data_dir: Path, documents: bool = True) -> WorkspaceStore:
    data_dir.mkdir(parents=True, exist_ok=True)
    db = data_dir / "bicholia.db"
    if db.exists():
        raise FileExistsError(f"{db} already exists. Point BICHOLIA_DATA_DIR at an empty folder.")
    store = seed_workspace(str(db))
    add_demo_records(store)
    fictionalise(store)
    add_emails(store)
    if documents:
        add_documents(data_dir)
    return store


if __name__ == "__main__":
    folder = Path(os.environ.get("BICHOLIA_DATA_DIR") or REPO_ROOT / "data" / "demo")
    try:
        store = seed_demo(folder)
    except FileExistsError as e:
        sys.exit(str(e))
    print(json.dumps({"folder": str(folder), "events": len(store.list_events()),
                      "vendors": len(store.list_vendors()), "people": len(store.list_people()),
                      "emails": len(EMAILS), "contracts": len(contracts())}, indent=2))
