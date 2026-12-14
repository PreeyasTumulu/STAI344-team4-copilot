"""Client privacy notice and grievance contact (COP-109, DPDP Act 2023 s5, s8(10), s13).

The planner is the Data Fiduciary for their clients' and guests' data. Before collecting it, they
owe each person a notice (s5) that says, item by item, what is collected, why, who receives it,
how long it is kept, how to withdraw consent or have it erased, and how to complain: first to the
planner's grievance contact (s8(10), s13), then to the Data Protection Board of India. s5(3) lets
the person read it in English or a language of the Eighth Schedule, so it comes in English and
Hindi.

* `notice_text(profile, lang)`: the notice as plain text to copy into WhatsApp or an email.
* `notice_pdf(profile, lang)`: the same text as an A4 PDF (Hindi uses the bundled Noto Sans
  Devanagari font, SIL Open Font License, see fonts/OFL.txt).
* `notice_version(profile)`: a stable ID for the exact wording, e.g. "v1-3fa2c91b". The same
  profile gives the same ID; any change to the wording gives a new one.
* `NoticeRegister`: records each version in `privacy_notices.json` (data folder, or
  BICHOLIA_DATA_DIR), so a consent record (COP-108) can say which notice the person was given.

Nothing here makes a network call; the notice is built from the local profile only.
"""
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

TEMPLATE_VERSION = 1  # bump when the wording below changes
LANGUAGES = {"en": "English", "hi": "हिन्दी (Hindi)"}
REGISTER_FILE = "privacy_notices.json"
ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = Path(__file__).resolve().parent / "fonts"
DEVANAGARI_FONT = "NotoSansDevanagari-Regular.ttf"

# Profile keys the planner fills in during onboarding and in Settings.
CONTACT_FIELDS = {
    "business_name": "Business name",
    "grievance_name": "Grievance contact name",
    "grievance_email": "Grievance contact email",
    "grievance_phone": "Grievance contact phone",
}


def contact(profile: Dict[str, Any]) -> Dict[str, str]:
    """The business name and grievance contact from the profile, stripped ('' when missing)."""
    return {key: str(profile.get(key) or "").strip() for key in CONTACT_FIELDS}


def missing_fields(profile: Dict[str, Any]) -> List[str]:
    """Labels of what the notice still needs: a business name, a contact name, and an email or a
    phone number (at least one way to reach the contact)."""
    c = contact(profile)
    missing = [CONTACT_FIELDS[k] for k in ("business_name", "grievance_name") if not c[k]]
    if not c["grievance_email"] and not c["grievance_phone"]:
        missing.append("Grievance contact email or phone")
    return missing


def cloud_allowed(profile: Dict[str, Any]) -> bool:
    """Cloud AI is named as a recipient only when the planner has not chosen local only."""
    return profile.get("privacy_level", "ask") != "local"


def _retention_days(profile: Dict[str, Any]) -> Optional[int]:
    """Days after the event that data is kept. Settings passes the live retention setting
    (`retention.get_days()`, COP-97) in `retention_days`, so the notice states it (COP-108)."""
    try:
        days = int(profile.get("retention_days"))
    except (TypeError, ValueError):
        return None
    return days if days > 0 else None


# ------------------------------------------------------------------ wording


def _sections_en(profile: Dict[str, Any]) -> List[tuple]:
    c = contact(profile)
    business = c["business_name"] or "your event planner"
    reach = " / ".join(x for x in (c["grievance_email"], c["grievance_phone"]) if x)
    days = _retention_days(profile)
    recipients = [
        "Google, only if we connect our Google Calendar or Gmail: event dates and vendor emails are "
        "kept in our Google account.",
        "The vendors we book for your event (for example the caterer or the venue), only the details "
        "they need to do their part.",
    ]
    if cloud_allowed(profile):
        recipients.append(
            "A cloud AI service (Groq or OpenRouter), only when our planning assistant cannot answer on "
            "our own laptop and we approve it for that question. Every such request is logged.")
    else:
        recipients.append("No AI service outside our laptop. Our planning assistant runs only on our own laptop.")
    keep = (f"We erase your data {days} days after your event." if days else
            "We erase your data once your event is over and nothing is owed, or sooner if you ask.")
    return [
        (f"Privacy notice from {business}", [
            "This notice explains how we use your personal data to plan your event, as required by the "
            "Digital Personal Data Protection Act, 2023. You can read it in English or Hindi.",
        ]),
        ("1. What we collect", [
            "Your name, phone number and email address.",
            "Event details: dates, venue, guest count and budget.",
            "Guest names and contact details that you share with us.",
            "Dietary, access or other special needs, only if you tell us.",
            "Quotes, contracts and payments with vendors for your event.",
        ]),
        ("2. Why we collect it", [
            "To plan and run your event: booking vendors, sharing schedules, sending reminders and "
            "tracking payments. We do not use it for anything else and we do not sell it.",
        ]),
        ("3. Who receives it", recipients),
        ("4. How long we keep it", [keep]),
        ("5. Your rights: withdraw consent or erase your data", [
            "You can withdraw your consent, ask to see, correct or erase your data at any time by "
            f"writing to {c['grievance_name'] or 'us'}{f' at {reach}' if reach else ''}. "
            "Withdrawing is as easy as giving consent. Once you withdraw, we stop using your data "
            "and erase it, unless a law requires us to keep it.",
        ]),
        ("6. Complaints", [
            f"Grievance contact: {c['grievance_name']}{f', {reach}' if reach else ''}.",
            "If you are not satisfied with our reply, you can complain to the Data Protection Board "
            "of India after first raising it with us.",
        ]),
    ]


def _sections_hi(profile: Dict[str, Any]) -> List[tuple]:
    c = contact(profile)
    business = c["business_name"] or "आपके इवेंट प्लानर"
    reach = " / ".join(x for x in (c["grievance_email"], c["grievance_phone"]) if x)
    days = _retention_days(profile)
    recipients = [
        "Google, केवल तभी जब हम अपना Google Calendar या Gmail जोड़ते हैं: इवेंट की तारीख़ें और "
        "वेंडर के ईमेल हमारे Google खाते में रहते हैं।",
        "आपके इवेंट के लिए बुक किए गए वेंडर (जैसे कैटरर या वेन्यू), केवल उतनी जानकारी जितनी उन्हें "
        "अपना काम करने के लिए चाहिए।",
    ]
    if cloud_allowed(profile):
        recipients.append(
            "एक क्लाउड AI सेवा (Groq या OpenRouter), केवल तभी जब हमारा प्लानिंग असिस्टेंट हमारे लैपटॉप पर "
            "जवाब न दे पाए और हम उस सवाल के लिए अनुमति दें। ऐसा हर अनुरोध दर्ज किया जाता है।")
    else:
        recipients.append("हमारे लैपटॉप के बाहर कोई AI सेवा नहीं। हमारा प्लानिंग असिस्टेंट केवल हमारे लैपटॉप पर चलता है।")
    keep = (f"आपके इवेंट के {days} दिन बाद हम आपका डेटा मिटा देते हैं।" if days else
            "आपका इवेंट पूरा होने और सारे भुगतान हो जाने पर हम आपका डेटा मिटा देते हैं, "
            "या आपके कहने पर उससे पहले।")
    return [
        (f"{business} की ओर से गोपनीयता सूचना", [
            "यह सूचना बताती है कि आपके इवेंट की योजना बनाने के लिए हम आपके व्यक्तिगत डेटा का उपयोग कैसे "
            "करते हैं, जैसा डिजिटल व्यक्तिगत डेटा संरक्षण अधिनियम, 2023 में ज़रूरी है। आप इसे हिन्दी या "
            "अंग्रेज़ी में पढ़ सकते हैं।",
        ]),
        ("1. हम क्या जानकारी लेते हैं", [
            "आपका नाम, फ़ोन नंबर और ईमेल पता।",
            "इवेंट की जानकारी: तारीख़ें, वेन्यू, मेहमानों की संख्या और बजट।",
            "मेहमानों के नाम और संपर्क, जो आप हमें देते हैं।",
            "खान-पान, पहुँच या कोई अन्य विशेष ज़रूरत, केवल अगर आप हमें बताएँ।",
            "आपके इवेंट के लिए वेंडरों के कोटेशन, अनुबंध और भुगतान।",
        ]),
        ("2. हम यह जानकारी क्यों लेते हैं", [
            "आपके इवेंट की योजना बनाने और उसे चलाने के लिए: वेंडर बुक करना, कार्यक्रम साझा करना, "
            "रिमाइंडर भेजना और भुगतान का हिसाब रखना। हम इसका उपयोग किसी और काम के लिए नहीं करते "
            "और इसे बेचते नहीं हैं।",
        ]),
        ("3. यह जानकारी किसे मिलती है", recipients),
        ("4. हम इसे कब तक रखते हैं", [keep]),
        ("5. आपके अधिकार: सहमति वापस लेना या डेटा मिटवाना", [
            "आप कभी भी अपनी सहमति वापस ले सकते हैं, या अपना डेटा देखने, सुधारने या मिटाने के लिए "
            f"{c['grievance_name'] or 'हमें'}{f' को {reach} पर' if reach else ''} लिख सकते हैं। "
            "सहमति वापस लेना उतना ही आसान है जितना सहमति देना। सहमति वापस लेने पर हम आपके डेटा का "
            "उपयोग बंद करके उसे मिटा देते हैं, जब तक कोई क़ानून उसे रखना ज़रूरी न बनाए।",
        ]),
        ("6. शिकायत", [
            f"शिकायत अधिकारी: {c['grievance_name']}{f', {reach}' if reach else ''}।",
            "अगर आप हमारे जवाब से संतुष्ट नहीं हैं, तो पहले हमसे बात करने के बाद आप भारतीय डेटा संरक्षण "
            "बोर्ड में शिकायत कर सकते हैं।",
        ]),
    ]


_SECTIONS = {"en": _sections_en, "hi": _sections_hi}


def _check_lang(lang: str) -> None:
    if lang not in _SECTIONS:
        raise ValueError(f"Unknown notice language '{lang}'. Choose one of: {', '.join(_SECTIONS)}.")


def notice_text(profile: Dict[str, Any], lang: str = "en") -> str:
    """The notice as plain text, ready to copy. The title is the first line; items are bullets."""
    _check_lang(lang)
    sections = _SECTIONS[lang](profile)
    lines: List[str] = []
    for i, (heading, items) in enumerate(sections):
        if i:
            lines.append("")
        lines.append(heading)
        bullet = "" if i == 0 or len(items) == 1 else "• "
        lines.extend(f"{bullet}{item}" for item in items)
    lines += ["", f"Notice version: {notice_version(profile)}"]
    return "\n".join(lines)


def notice_version(profile: Dict[str, Any]) -> str:
    """ID of the exact wording in both languages: "v<template>-<first 8 of its sha256>"."""
    wording = json.dumps({lang: build(profile) for lang, build in _SECTIONS.items()}, ensure_ascii=False,
                         sort_keys=True)
    return f"v{TEMPLATE_VERSION}-{hashlib.sha256(wording.encode('utf-8')).hexdigest()[:8]}"


# ------------------------------------------------------------------ PDF


def _escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _html(profile: Dict[str, Any], lang: str) -> str:
    sections = _SECTIONS[lang](profile)
    parts = []
    for i, (heading, items) in enumerate(sections):
        parts.append(f"<h1>{_escape(heading)}</h1>" if i == 0 else f"<h2>{_escape(heading)}</h2>")
        if i == 0 or len(items) == 1:
            parts += [f"<p>{_escape(item)}</p>" for item in items]
        else:
            parts.append("<ul>" + "".join(f"<li>{_escape(item)}</li>" for item in items) + "</ul>")
    parts.append(f'<p class="version">Notice version: {notice_version(profile)}</p>')
    return "<body>" + "".join(parts) + "</body>"


def _css(lang: str) -> str:
    family = "sans-serif"
    css = ""
    if lang == "hi":
        css = f"@font-face {{ font-family: deva; src: url({DEVANAGARI_FONT}); }}\n"
        family = "deva"
    return css + (
        f"body {{ font-family: {family}; font-size: 11pt; line-height: 1.4; }}\n"
        "h1 { font-size: 16pt; } h2 { font-size: 12.5pt; margin-top: 10pt; }\n"
        ".version { font-size: 8pt; color: #666; margin-top: 16pt; }"
    )


def notice_pdf(profile: Dict[str, Any], lang: str = "en") -> bytes:
    """The notice as an A4 PDF (bytes)."""
    _check_lang(lang)
    import io

    import pymupdf

    archive = pymupdf.Archive(str(FONT_DIR)) if lang == "hi" else None
    story = pymupdf.Story(html=_html(profile, lang), user_css=_css(lang), archive=archive)
    buffer = io.BytesIO()
    writer = pymupdf.DocumentWriter(buffer)
    page_rect = pymupdf.paper_rect("a4")
    content = page_rect + (50, 50, -50, -50)
    more = True
    while more:
        device = writer.begin_page(page_rect)
        more, _ = story.place(content)
        story.draw(device)
        writer.end_page()
    writer.close()
    # Embed only the glyphs used, so the PDF stays small to share.
    doc = pymupdf.open("pdf", buffer.getvalue())
    doc.set_metadata({"title": f"Privacy notice ({LANGUAGES[lang]}) {notice_version(profile)}",
                      "creator": "Bicholia"})
    doc.subset_fonts()
    data = doc.tobytes(garbage=4, deflate=True)
    doc.close()
    return data


# ------------------------------------------------------------------ register


def _data_dir() -> Path:
    return Path(os.environ.get("BICHOLIA_DATA_DIR") or ROOT / "data")


class NoticeRegister:
    """Every notice version the planner has generated, in `privacy_notices.json`:
    {"version": 1, "notices": [{"version", "recorded_at", "template", "business_name", "grievance_contact"}]}.
    The consent register (COP-108) stores the version ID with each consent."""

    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else _data_dir() / REGISTER_FILE

    def all(self) -> List[Dict[str, Any]]:
        try:
            return list(json.loads(self.path.read_text(encoding="utf-8")).get("notices") or [])
        except (FileNotFoundError, ValueError):
            return []

    def get(self, version: str) -> Optional[Dict[str, Any]]:
        return next((n for n in self.all() if n["version"] == version), None)

    def latest(self) -> Optional[Dict[str, Any]]:
        notices = self.all()
        return notices[-1] if notices else None

    def record(self, profile: Dict[str, Any], now: Optional[datetime] = None) -> Dict[str, Any]:
        """Record the current notice version (once; recording it again returns the first record)."""
        version = notice_version(profile)
        existing = self.get(version)
        if existing:
            return existing
        c = contact(profile)
        entry = {
            "version": version,
            "recorded_at": (now or datetime.now(timezone.utc)).isoformat(timespec="seconds"),
            "template": TEMPLATE_VERSION,
            "business_name": c["business_name"],
            "grievance_contact": {"name": c["grievance_name"], "email": c["grievance_email"],
                                  "phone": c["grievance_phone"]},
            "cloud_ai_named": cloud_allowed(profile),
            "retention_days": _retention_days(profile),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        notices = self.all() + [entry]
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "notices": notices}, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(self.path)
        return entry
