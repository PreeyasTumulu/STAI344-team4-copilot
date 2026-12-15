"""Children's data (DPDP Act 2023, s9; COP-121).

A planner may hold a child's details (a guest at a birthday, a flower girl at a wedding) only with
verifiable consent from a parent or guardian. In the people register (COP-100) that means a person
marked as a minor must have:

- a guardian: another person in the register (`guardian_id`, an adult whose consent is not
  withdrawn), or a guardian's name and a way to reach them (`guardian_name` and
  `guardian_contact`);
- consent recorded: how it was given (`consent_source`) and when (`consent_given_at`). For a minor
  this is the guardian's consent.

`problems()` says what is missing, in words for the planner. The Privacy centre and the Events page
refuse to save a minor while it returns anything. Cloud prompts are handled by Megh's redaction
(COP-96): `redact.people()` reads `is_minor` from the register, and a minor's full name blocks the
call (`MinorDataBlocked`).

Nothing here writes to the database.
"""
from __future__ import annotations

from typing import Any, Iterable, List, Optional

MINOR_BADGE = "🧒 Minor"
WITHDRAWN_BADGE = "⛔ Consent withdrawn"


def guardian_of(person: Any, store: Any = None) -> Optional[Any]:
    """The guardian's own register entry, when the minor links to one that exists."""
    gid = getattr(person, "guardian_id", None)
    if not gid or store is None:
        return None
    try:
        return store.get_person(gid)
    except Exception:
        return None


def problems(person: Any, store: Any = None) -> List[str]:
    """What stops this person from being saved as a minor. Empty for adults, and for a minor
    whose guardian and consent are both recorded."""
    if not getattr(person, "is_minor", False):
        return []
    found: List[str] = []

    gid = getattr(person, "guardian_id", None)
    if gid:
        guardian = guardian_of(person, store)
        if guardian is None:
            found.append("the guardian picked is not in the register")
        elif getattr(guardian, "id", None) and guardian.id == getattr(person, "id", None):
            found.append("a minor can't be their own guardian")
        elif getattr(guardian, "is_minor", False):
            found.append("the guardian is also marked as a minor")
        elif getattr(guardian, "withdrawn_at", None):
            found.append("the guardian has withdrawn their consent")
    else:
        if not (getattr(person, "guardian_name", None) or "").strip():
            found.append("a guardian's name")
        if not (getattr(person, "guardian_contact", None) or "").strip():
            found.append("a way to reach the guardian (phone or email)")

    if not getattr(person, "consent_source", None):
        found.append("how the guardian gave consent")
    if not getattr(person, "consent_given_at", None):
        found.append("when the guardian gave consent")
    return found


def badges(person: Any) -> List[str]:
    """Badges to show next to a person's name, wherever they appear."""
    out = []
    if getattr(person, "is_minor", False):
        out.append(MINOR_BADGE)
    if getattr(person, "withdrawn_at", None):
        out.append(WITHDRAWN_BADGE)
    return out


def label(person: Any) -> str:
    """A person's name with their badges, e.g. "Aria Kapoor · 🧒 Minor"."""
    return " · ".join([person.name, *badges(person)])


def minors_named_in(text: str, people: Iterable[Any]) -> List[str]:
    """Names of minors that a piece of text mentions (a timeline item, a note), by full name or by
    first name (not the surname, which a parent shares), so the page can badge it.
    Case-insensitive, whole words only."""
    import re

    text = text or ""
    names = []
    for p in people:
        if not getattr(p, "is_minor", False) or not getattr(p, "name", None):
            continue
        words = p.name.split()
        parts = [" ".join(words)] + ([words[0]] if len(words[0]) >= 3 else [])
        if any(re.search(r"(?<!\w)" + re.escape(part) + r"(?!\w)", text, re.IGNORECASE) for part in parts):
            names.append(p.name)
    return names
