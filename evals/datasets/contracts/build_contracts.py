"""Builds sample vendor contract and quotation PDFs for the event-scoped RAG eval set (COP-59 / W-03).

Generates 3 synthetic PDFs tagged to workspace events (Mehta Wedding and Kapoor Anniversary).
Run with:
    python evals/datasets/contracts/build_contracts.py
"""
import os
import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))


def build_all():
    os.makedirs(HERE, exist_ok=True)

    # 1. Catering Contract (Mehta Wedding)
    doc1 = pymupdf.open()
    p1 = doc1.new_page()
    p1.insert_text((50, 70), "CATERING SERVICES AGREEMENT — MEHTA WEDDING", fontsize=14)
    p1.insert_text(
        (50, 100),
        "Event ID: evt_mehta_wedding | Client: Aarav & Diya Mehta\n"
        "Vendor: Spice Symphony Gourmet Catering (Vendor ID: vnd_spice_symphony)\n"
        "Total Contract Value: INR 450,000 for 350 guests.",
        fontsize=11,
    )
    p1.insert_text(
        (50, 160),
        "Payment Schedule:\n"
        "- Advance deposit of 30% (INR 135,000) payable upon signing.\n"
        "- Milestone payment of 50% (INR 225,000) due 14 days before the event (December 1, 2026).\n"
        "- Final payment of 20% (INR 90,000) payable on the event morning.",
        fontsize=10,
    )
    p1.insert_text(
        (50, 240),
        "Headcount Deadline:\n"
        "Final confirmed guest headcount must be provided at least 7 business days before the event date.\n"
        "Any additional guests above 350 are billed at INR 1,400 per plate.",
        fontsize=10,
    )

    p2 = doc1.new_page()
    p2.insert_text((50, 70), "CATERING SERVICES AGREEMENT — TERMS & CONDITIONS", fontsize=14)
    p2.insert_text(
        (50, 100),
        "Cancellation Policy:\n"
        "- Cancellations made more than 30 days prior receive an 80% refund of advance deposit.\n"
        "- Cancellations made 15 to 30 days prior receive a 50% refund.\n"
        "- Cancellations within 14 days of December 15, 2026 forfeit all deposits and are non-refundable.",
        fontsize=10,
    )
    p2.insert_text(
        (50, 190),
        "Menu Specifics & Dietary Logistics:\n"
        "- Dedicated pure Jain vegetarian cooking counter with separated cutlery.\n"
        "- Live Amritsari kulcha and chaat stations operational during cocktail hour.\n"
        "- Bespoke artisanal dessert bar including rabri jalebi and kulfi.",
        fontsize=10,
    )
    p2.insert_text(
        (50, 270),
        "Force Majeure:\n"
        "If event cannot occur due to government curfew or venue closure, client may reschedule within 6 months without fee.",
        fontsize=10,
    )
    doc1.save(os.path.join(HERE, "mehta_wedding_catering_contract.pdf"))
    doc1.close()

    # 2. Venue Contract (Mehta Wedding)
    doc2 = pymupdf.open()
    p1 = doc2.new_page()
    p1.insert_text((50, 70), "VENUE BOOKING AGREEMENT — GRAND CRYSTAL BALLROOM", fontsize=14)
    p1.insert_text(
        (50, 100),
        "Event ID: evt_mehta_wedding | Venue: Grand Crystal Ballroom, Mumbai\n"
        "Client: Aarav & Diya Mehta | Date of Event: December 15, 2026\n"
        "Hire Period: 10:00 AM to 11:30 PM.",
        fontsize=11,
    )
    p1.insert_text(
        (50, 160),
        "Noise Curfew Regulations:\n"
        "Per Mumbai municipal police regulations, outdoor amplified sound and DJ music must strictly cease by 11:00 PM.\n"
        "Indoor ambient music may continue until 11:30 PM.",
        fontsize=10,
    )
    p1.insert_text(
        (50, 230),
        "Setup and Decor Access:\n"
        "Decorators and floral vendors are permitted access to the ballroom starting at 8:00 AM on the event morning.\n"
        "Teardown must be completed by 2:00 AM the following morning.",
        fontsize=10,
    )

    p2 = doc2.new_page()
    p2.insert_text((50, 70), "VENUE BOOKING AGREEMENT — FINANCIAL TERMS", fontsize=14)
    p2.insert_text(
        (50, 100),
        "Security Damage Deposit:\n"
        "A refundable security deposit of INR 50,000 must be deposited 7 days prior to the event.\n"
        "The deposit will be refunded in full within 5 business days after post-event damage inspection.",
        fontsize=10,
    )
    p2.insert_text(
        (50, 180),
        "Liquor & Bar Guidelines:\n"
        "A valid one-day banquet liquor license (FL-4) must be secured 3 days in advance.\n"
        "Glassware is provided by venue; outside mixologists must register with banquet management.",
        fontsize=10,
    )
    doc2.save(os.path.join(HERE, "mehta_wedding_venue_contract.pdf"))
    doc2.close()

    # 3. Photography Quote (Kapoor Anniversary)
    doc3 = pymupdf.open()
    p1 = doc3.new_page()
    p1.insert_text((50, 70), "PHOTOGRAPHY & CINEMATOGRAPHY QUOTE — LENS & LIGHT", fontsize=14)
    p1.insert_text(
        (50, 100),
        "Event ID: evt_kapoor_anniversary | Client: Rajesh Kapoor\n"
        "Vendor: Lens & Light Studio (Vendor ID: vnd_lens_light)\n"
        "Package: Silver Jubilee Cinematic Celebration | Total Quoted: INR 150,000.",
        fontsize=11,
    )
    p1.insert_text(
        (50, 160),
        "Coverage Details:\n"
        "- 8 continuous hours of event coverage on November 20, 2026 at Taj Lands End.\n"
        "- 2 candid photographers and 1 traditional cinematographer.",
        fontsize=10,
    )
    p1.insert_text(
        (50, 220),
        "Overtime Policy:\n"
        "Additional coverage beyond 8 hours is billed at INR 10,000 per extra hour or part thereof.",
        fontsize=10,
    )

    p2 = doc3.new_page()
    p2.insert_text((50, 70), "DELIVERABLES & ARCHIVAL SPECIFICATIONS", fontsize=14)
    p2.insert_text(
        (50, 100),
        "Delivery Schedule:\n"
        "- 30 preview teasers delivered within 48 hours for social media sharing.\n"
        "- Full gallery of 400 edited high-resolution images delivered within 21 working days.\n"
        "- 5-minute cinematic highlight video delivered within 30 working days.",
        fontsize=10,
    )
    p2.insert_text(
        (50, 190),
        "Raw Footage Policy:\n"
        "Unedited raw camera footage and master audio files are archived for 90 days.\n"
        "Raw delivery is available on a 1TB encrypted external drive for an optional fee of INR 15,000.",
        fontsize=10,
    )
    doc3.save(os.path.join(HERE, "kapoor_anniversary_photography_quote.pdf"))
    doc3.close()


if __name__ == "__main__":
    build_all()
    print("Contracts built successfully.")
