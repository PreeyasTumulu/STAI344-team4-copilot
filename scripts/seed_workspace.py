"""Seed script for the Bicholia event planner workspace (COP-57).

Populates data/bicholia.db with 3 realistic demo events and 12 vendors across categories,
plus sample assignments, tasks, payments, and notes. Used by UI and evals.
"""
import os
import sys
from datetime import date, datetime, timedelta

# Ensure repo root is on sys.path
REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from core.workspace.models import (
    Client, Event, Vendor, Assignment, Task, Payment, Note, TimelineItem,
    Person, EventStatus, VendorCategory, AssignmentStatus, PaymentStatus,
    PersonRole, ConsentSource,
)
from core.workspace.store import WorkspaceStore


def seed_workspace(db_path: str = None) -> WorkspaceStore:
    store = WorkspaceStore(db_path)

    # 1. Clients
    c1 = store.create_client(Client(id="cli_mehta", name="Aarav & Priya Mehta", email="priya.mehta@gmail.com", phone="+91 98201 12345", notes="Wedding in Jaipur, prefers classic royal theme"))
    c2 = store.create_client(Client(id="cli_nexus", name="Nexus Innovations Ltd (Rajiv Sen)", email="rajiv@nexus.io", phone="+91 98110 54321", notes="Annual tech conference & product launch gala"))
    c3 = store.create_client(Client(id="cli_kapoor", name="Sunita Kapoor", email="sunita.k@outlook.com", phone="+91 99300 67890", notes="50th Birthday celebration at beachfront villa"))

    # 2. Events
    today = date.today()
    e1 = store.create_event(Event(
        id="evt_mehta_wedding",
        title="Mehta Royal Wedding",
        event_type="wedding",
        client_id=c1.id,
        event_date=today + timedelta(days=45),
        venue="Fairmont Palace, Jaipur",
        guest_count=350,
        budget=2500000.0,
        status=EventStatus.PLANNING,
        notes="3-day celebration: Mehendi, Sangeet, and Grand Reception."
    ))

    e2 = store.create_event(Event(
        id="evt_nexus_gala",
        title="Nexus AI Product Launch Gala",
        event_type="corporate",
        client_id=c2.id,
        event_date=today + timedelta(days=20),
        venue="The Oberoi Grand, Mumbai",
        guest_count=200,
        budget=1200000.0,
        status=EventStatus.CONFIRMED,
        notes="High-profile media attendees, keynote audio-visual setup required."
    ))

    e3 = store.create_event(Event(
        id="evt_kapoor_50th",
        title="Sunita's Golden Jubilee Birthday",
        event_type="birthday",
        client_id=c3.id,
        event_date=today + timedelta(days=12),
        venue="Coastal Villa, Alibag",
        outdoor=True,
        guest_count=80,
        budget=600000.0,
        status=EventStatus.IN_PROGRESS,
        notes="Intimate sunset cocktail & live jazz dinner."
    ))

    # 3. 12 Vendors across categories
    vendors_data = [
        ("ven_fairmont", "Fairmont Palace Jaipur", VendorCategory.VENUE, "Digvijay Singh", "events@fairmontjaipur.com", "+91 141 660 8888", 4.9, "Luxury heritage palace venue"),
        ("ven_oberoi", "The Oberoi Grand Mumbai", VendorCategory.VENUE, "Anita Roy", "banquets.mumbai@oberoihotels.com", "+91 22 6632 5757", 4.8, "Premier corporate ballroom"),
        ("ven_royal_caterers", "Royal Feast Catering", VendorCategory.CATERING, "Chef Manjit", "manjit@royalfeast.in", "+91 98200 11223", 4.7, "Specializes in authentic Rajasthani and global cuisines"),
        ("ven_gourmet_kraft", "Gourmet Kraft Hospitality", VendorCategory.CATERING, "Vikram Malhotra", "vikram@gourmetkraft.com", "+91 98199 44556", 4.6, "Live experiential food stations and cocktail canapes"),
        ("ven_rosa_florals", "Rosa Florals & Decor", VendorCategory.FLORIST, "Rosa D'Souza", "rosa@rosaflorals.com", "+91 98210 99887", 4.9, "Exquisite floral installations and mandap decor"),
        ("ven_lumiere_decor", "Lumiere Event Styling", VendorCategory.DECOR, "Sameer Khan", "sameer@lumiereevents.com", "+91 98330 22334", 4.7, "Modern thematic lighting and stage production"),
        ("ven_stories_photo", "Stories by Joseph Radhik", VendorCategory.PHOTOGRAPHY, "Joseph Radhik", "info@josephradhik.com", "+91 98202 33445", 5.0, "Celebrity wedding photographer"),
        ("ven_cinematic_motion", "Cinematic Motion Films", VendorCategory.VIDEOGRAPHY, "Arjun Verma", "arjun@cinematicmotion.in", "+91 98111 66778", 4.8, "4K cinematic wedding and event trailers"),
        ("ven_dj_aqeel", "DJ Aqeel Entertainment", VendorCategory.MUSIC_DJ, "Aqeel Ali", "bookings@djaqeel.com", "+91 98201 55667", 4.8, "Bollywood & commercial DJ with state-of-the-art sound"),
        ("ven_jazz_collective", "Bombay Jazz Collective", VendorCategory.MUSIC_DJ, "Neville Bharucha", "neville@bombayjazz.org", "+91 98203 77889", 4.9, "Live 5-piece jazz ensemble"),
        ("ven_glam_makeovers", "Glam Makeovers by Shreya", VendorCategory.HAIR_MAKEUP, "Shreya Shah", "shreya@glammakeovers.in", "+91 98205 88990", 4.7, "Bridal and celebrity HD makeup"),
        ("ven_royal_invites", "The Royal Paperie Co", VendorCategory.INVITATIONS, "Aditi Singhania", "aditi@royalpaperie.com", "+91 98204 11442", 4.6, "Handcrafted bespoke wedding cards and digital invites"),
    ]

    for vid, name, cat, cname, email, phone, rating, notes in vendors_data:
        store.create_vendor(Vendor(
            id=vid, name=name, category=cat, contact_name=cname,
            email=email, phone=phone, rating=rating, notes=notes
        ))

    # 4. Assignments
    # Mehta Wedding assignments
    asg1 = store.create_assignment(Assignment(
        id="asg_mehta_venue", event_id=e1.id, vendor_id="ven_fairmont", role="Palace Venue & Rooms",
        quoted_amount=1200000.0, contracted_amount=1150000.0, status=AssignmentStatus.CONTRACTED, notes="Contract signed, 40 rooms reserved"
    ))
    asg2 = store.create_assignment(Assignment(
        id="asg_mehta_florist", event_id=e1.id, vendor_id="ven_rosa_florals", role="Floral Mandap & Decor",
        quoted_amount=380000.0, contracted_amount=350000.0, status=AssignmentStatus.CONTRACTED, notes="Pastel roses and jasmine theme"
    ))
    asg3 = store.create_assignment(Assignment(
        id="asg_mehta_photo", event_id=e1.id, vendor_id="ven_stories_photo", role="Candid Photography",
        quoted_amount=400000.0, contracted_amount=400000.0, status=AssignmentStatus.CONFIRMED, notes="Pre-wedding shoot included"
    ))
    asg4 = store.create_assignment(Assignment(
        id="asg_mehta_caterer", event_id=e1.id, vendor_id="ven_royal_caterers", role="Gourmet Catering",
        quoted_amount=600000.0, contracted_amount=None, status=AssignmentStatus.QUOTED, notes="Tasting session scheduled next week"
    ))

    # Nexus Gala assignments
    asg5 = store.create_assignment(Assignment(
        id="asg_nexus_venue", event_id=e2.id, vendor_id="ven_oberoi", role="Grand Ballroom",
        quoted_amount=500000.0, contracted_amount=480000.0, status=AssignmentStatus.CONTRACTED, notes="AV screens & projector rig included"
    ))
    asg6 = store.create_assignment(Assignment(
        id="asg_nexus_catering", event_id=e2.id, vendor_id="ven_gourmet_kraft", role="Launch Dinner & Cocktails",
        quoted_amount=350000.0, contracted_amount=320000.0, status=AssignmentStatus.CONTRACTED, notes="Molecular gastronomy bar"
    ))

    # Kapoor 50th assignments
    asg7 = store.create_assignment(Assignment(
        id="asg_kapoor_music", event_id=e3.id, vendor_id="ven_jazz_collective", role="Live Sunset Jazz Band",
        quoted_amount=120000.0, contracted_amount=110000.0, status=AssignmentStatus.CONFIRMED, notes="3 sets of 45 mins"
    ))

    # 5. Tasks
    store.create_task(Task(event_id=e1.id, title="Finalize Mehendi lunch menu with Royal Feast", due_date=today + timedelta(days=5), owner="Priya Mehta", is_done=False))
    store.create_task(Task(event_id=e1.id, title="Collect 50% advance for Rosa Florals", due_date=today + timedelta(days=7), owner="Gayatri", is_done=False))
    store.create_task(Task(event_id=e1.id, title="Confirm room allocations spreadsheet with Fairmont", due_date=today + timedelta(days=14), owner="Gayatri", is_done=True))

    store.create_task(Task(event_id=e2.id, title="Dry run keynote presentation slides on Oberoi LED wall", due_date=today + timedelta(days=15), owner="Rajiv Sen", is_done=False))
    store.create_task(Task(event_id=e2.id, title="Review dietary restrictions for VIP invitees", due_date=today + timedelta(days=10), owner="Anton", is_done=False))

    store.create_task(Task(event_id=e3.id, title="Send cake design reference to baker", due_date=today + timedelta(days=2), owner="Sunita", is_done=True))
    store.create_task(Task(event_id=e3.id, title="Confirm Alibaug speedboat transfers for guests", due_date=today + timedelta(days=4), owner="Preeyas", is_done=False))

    # 6. Payments
    # Due payments
    store.create_payment(Payment(
        id="pay_mehta_fairmont_2", assignment_id=asg1.id, event_id=e1.id, amount=300000.0,
        due_date=today + timedelta(days=10), status=PaymentStatus.PENDING, notes="Second installment for Fairmont venue"
    ))
    store.create_payment(Payment(
        id="pay_mehta_rosa_adv", assignment_id=asg2.id, event_id=e1.id, amount=100000.0,
        due_date=today + timedelta(days=7), status=PaymentStatus.PENDING, notes="Advance deposit for floral procurement"
    ))
    store.create_payment(Payment(
        id="pay_nexus_gourmet_adv", assignment_id=asg6.id, event_id=e2.id, amount=150000.0,
        due_date=today + timedelta(days=5), status=PaymentStatus.PENDING, notes="Catering advance for Gourmet Kraft"
    ))
    # Already paid payment
    store.create_payment(Payment(
        id="pay_mehta_fairmont_1", assignment_id=asg1.id, event_id=e1.id, amount=500000.0,
        due_date=today - timedelta(days=15), paid_date=today - timedelta(days=14), status=PaymentStatus.PAID, notes="Initial booking token amount"
    ))

    # 7. Notes
    store.create_note(Note(event_id=e1.id, content="Bride requested organic marigold flowers for the Haldi morning ceremony.", author="Gayatri"))
    store.create_note(Note(event_id=e2.id, content="Press NDA required for attendees before entering product display room.", author="Rajiv"))

    # 8. Timeline / Run of Show (COP-78)
    store.create_timeline_item(TimelineItem(
        id="tl_mehta_florist", event_id=e1.id, time="14:00", title="Floral mandap & entrance installation",
        vendor_id="ven_rosa_florals", call_time="11:30", notes="Service lift access via Gate B",
    ))
    store.create_timeline_item(TimelineItem(
        id="tl_mehta_catering", event_id=e1.id, time="18:30", title="Chaat & cocktail canapes service opens",
        vendor_id="ven_royal_caterers", call_time="16:00", notes="Pure Jain counter at West Lawn",
    ))
    store.create_timeline_item(TimelineItem(
        id="tl_mehta_photo", event_id=e1.id, time="19:30", title="Baraat & couple portraits",
        vendor_id="ven_stories_photo", call_time="17:30", notes="Getting-ready shots start 17:30",
    ))
    store.create_timeline_item(TimelineItem(
        id="tl_nexus_av", event_id=e2.id, time="17:00", title="LED wall & keynote sound check",
        vendor_id="ven_oberoi", call_time="15:00", notes="Test HDMI backup feed",
    ))
    store.create_timeline_item(TimelineItem(
        id="tl_kapoor_jazz", event_id=e3.id, time="18:00", title="Sunset jazz first set",
        vendor_id="ven_jazz_collective", call_time="16:30", notes="Deck terrace setup",
    ))

    # 9. People & Consent Register (COP-100)
    from datetime import timezone
    consent_ts = datetime.now(timezone.utc) - timedelta(days=20)
    notice_ts = consent_ts - timedelta(hours=1)
    store.create_person(Person(
        id="per_mehta_priya",
        name="Priya Mehta",
        role=PersonRole.CLIENT,
        event_id=e1.id,
        email="priya.mehta@gmail.com",
        phone="+91 98201 12345",
        purpose="Wedding planning & vendor coordination",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.FORM,
        consent_given_at=consent_ts,
    ))
    store.create_person(Person(
        id="per_nexus_rajiv",
        name="Rajiv Sen",
        role=PersonRole.CLIENT,
        event_id=e2.id,
        email="rajiv@nexus.io",
        phone="+91 98110 54321",
        purpose="Corporate gala planning",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.EMAIL,
        consent_given_at=consent_ts,
    ))
    store.create_person(Person(
        id="per_kapoor_sunita",
        name="Sunita Kapoor",
        role=PersonRole.CLIENT,
        event_id=e3.id,
        email="sunita.k@outlook.com",
        phone="+91 99300 67890",
        purpose="Birthday celebration coordination & guardian consent",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.FORM,
        consent_given_at=consent_ts,
    ))
    store.create_person(Person(
        id="per_guest_rohan",
        name="Rohan Mehta",
        role=PersonRole.GUEST,
        event_id=e1.id,
        email="rohan.mehta@example.com",
        phone="+91 98201 55501",
        purpose="RSVP, seating & dietary accommodations",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.FORM,
        consent_given_at=consent_ts,
        notes="Vegetarian menu preference",
    ))
    store.create_person(Person(
        id="per_guest_aria",
        name="Aria Kapoor",
        role=PersonRole.GUEST,
        event_id=e3.id,
        purpose="Kids activity & kids menu planning",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.FORM,
        consent_given_at=consent_ts,
        is_minor=True,
        guardian_id="per_kapoor_sunita",
        guardian_name="Sunita Kapoor",
        guardian_contact="sunita.k@outlook.com",
        notes="Minor guest; guardian consent logged under per_kapoor_sunita",
    ))
    store.create_person(Person(
        id="per_guest_kabir",
        name="Kabir Sharma",
        role=PersonRole.GUEST,
        event_id=e1.id,
        email="kabir.sharma@example.com",
        phone="+91 98201 55509",
        purpose="RSVP & travel coordination",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.EMAIL,
        consent_given_at=consent_ts,
        withdrawn_at=consent_ts + timedelta(days=10),
        notes="Withdrew RSVP & marketing consent",
    ))
    store.create_person(Person(
        id="per_vc_royal",
        name="Vikram Khanna",
        role=PersonRole.VENDOR_CONTACT,
        event_id=e1.id,
        vendor_id="ven_royal_caterers",
        email="vikram@royalfeast.in",
        phone="+91 98290 22222",
        purpose="Vendor coordination & billing",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.EMAIL,
        consent_given_at=consent_ts,
    ))
    store.create_person(Person(
        id="per_vc_rosa",
        name="Meera Desai",
        role=PersonRole.VENDOR_CONTACT,
        event_id=e1.id,
        vendor_id="ven_rosa_florals",
        email="meera@rosaflorals.in",
        phone="+91 98290 33333",
        purpose="Floral setup coordination",
        notice_given_at=notice_ts,
        notice_version="v1.0",
        consent_source=ConsentSource.VERBAL,
        consent_given_at=consent_ts,
    ))

    return store


if __name__ == "__main__":
    # Same folder the app reads (BICHOLIA_DATA_DIR, else data/), as the demo script expects.
    data_dir = os.environ.get("BICHOLIA_DATA_DIR") or os.path.join(REPO_ROOT, "data")
    os.makedirs(data_dir, exist_ok=True)
    db_file = os.path.join(data_dir, "bicholia.db")
    print(f"Seeding Bicholia workspace into {db_file}...")
    s = seed_workspace(db_file)
    events = s.list_events()
    vendors = s.list_vendors()
    payments_due = s.list_payments_due(days=30)
    print(f"Successfully seeded: {len(events)} events, {len(vendors)} vendors, {len(payments_due)} payments due.")
