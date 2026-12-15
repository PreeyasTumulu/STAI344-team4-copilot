"""Redact personal data before a cloud AI call, and put it back in the answer (COP-96, DPDP s4, s16).

When the planner allows a cloud model, only what the model needs should leave the laptop. Before
an `external_ai` request, names, phone numbers, emails and UPI/bank/IFSC numbers are swapped for
placeholders (`[PERSON_1]`, `[PHONE_1]`, ...). The answer comes back with placeholders, and the
real values are put back locally. The mapping never leaves the laptop and is not logged.

People whose record is marked as a minor are never sent, not even redacted (DPDP s9): a request
that mentions one is stopped with `MinorDataBlocked` before anything goes out.

Used by:
- the agent's cloud models (`RedactingModel` in core/llm/agent_model.py wraps every model whose
  destination is `external_ai`; the graph keeps one `Redactor` per run, so a name gets the same
  placeholder in every step, and restores the answer and tool arguments),
- `OpenAICompatibleClient.generate` (core/llm/cloud.py), one `Redactor` per call,
- the privacy prompt: `redacted_preview` shows the question exactly as it will be sent.

Names come from `people()`: the workspace's clients and vendor contacts today. The people and
consent register (COP-100) adds guests and the minor flag through `list_people()`.
"""
from __future__ import annotations

import contextvars
import logging
import re
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from core.privacy.egress import DestClass, EgressDenied

log = logging.getLogger(__name__)

# Order matters: emails before UPI IDs (both have an @), phones before bank account numbers.
_SEP = r"[ \t\u00a0.()-]{1,3}"
PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b")),
    # "priya [at] gmail [dot] com", "priya (at) gmail.com", "priya at gmail dot com" (COP-111). A bare
    # "at" only counts with a spelled-out "dot", so "meet at hotel.com" style text is left alone.
    ("EMAIL", re.compile(r"\b[\w.%+-]+\s*[\[(]\s*at\s*[\])]\s*[\w-]+(?:\s*(?:\.|[\[(]\s*dot\s*[\])]|\bdot\b)\s*[\w-]+)+"
                         r"|\b[\w.%+-]+ at [\w-]+(?: dot [\w-]+)+\b", re.IGNORECASE)),
    ("UPI", re.compile(r"\b[A-Za-z0-9._-]{2,}@[A-Za-z]{2,}\b")),
    ("IFSC", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b", re.IGNORECASE)),
    # Indian mobiles (+91 / 0 prefix optional), in one piece or split by spaces, dots, dashes or
    # brackets the ways people write them: 5-5, 4-3-3, 3-3-4, 2-4-4. Then other +country numbers.
    ("PHONE", re.compile(r"(?<![\w+])(?:(?:\+|00)91[\s-]?|0)?(?:[6-9]\d{9}|[6-9]\d{4}" + _SEP + r"\d{5}"
                         r"|[6-9]\d{3}" + _SEP + r"\d{3}" + _SEP + r"\d{3}|[6-9]\d{2}" + _SEP + r"\d{3}" + _SEP
                         + r"\d{4}|[6-9]\d" + _SEP + r"\d{4}" + _SEP + r"\d{4})(?!\d)"
                         r"|(?<![\w+])\+\d{1,3}[\s-]?\d{2,4}(?:[\s-]?\d{2,4}){2,3}\b")),
    # In one piece, or in groups of four as on a passbook or card.
    ("ACCOUNT", re.compile(r"\b\d{9,18}\b|\b\d{4}(?:[ -]\d{4}){2,3}(?:[ -]\d{1,3})?\b")),
]
MIN_NAME_PART = 3  # "Priya Mehta" also hides "Priya" and "Mehta" on their own; "Om" is too short
# Words in a client or company name that identify nobody.
NAME_STOPWORDS = frozenset({"and", "the", "ltd", "pvt", "llp", "inc", "company", "family", "mrs"})
_NAME_SPLIT = re.compile(r"[&/,()\[\]+]|\band\b", re.IGNORECASE)  # "Aarav & Priya Mehta", "Nexus Ltd (Rajiv Sen)"
PLACEHOLDER = re.compile(r"\[(PERSON|PHONE|EMAIL|UPI|IFSC|ACCOUNT)_\d+(?:_\d+)?\]")
# Fields of a pydantic-ai message dump that are never personal data and must stay as they are.
SKIP_KEYS = frozenset({"part_kind", "kind", "tool_name", "tool_call_id", "timestamp", "id", "run_id",
                       "provider_name", "tool_kind", "conversation_id", "model_name", "finish_reason",
                       "provider_response_id", "provider_url", "_kind", "outcome", "state"})


class MinorDataBlocked(EgressDenied):
    """The request mentions someone marked as a minor. Nothing is sent, not even redacted."""

    def __init__(self, destination: str = "external_ai"):
        super().__init__(
            "This question includes a person marked as a minor. A child's data is never sent to a "
            "cloud model, so nothing was sent. Ask it without their name, or use the local model.",
            destination, DestClass.EXTERNAL_AI,
        )


@dataclass(frozen=True)
class Person:
    name: str
    is_minor: bool = False


class Redactor:
    """Swaps personal data for placeholders and back. One instance per conversation, so the same
    value always gets the same placeholder.

    A full name is hidden however it is typed. A first or last name on its own is hidden only when it
    is capitalised, because many names are also everyday words ("may", "diya", "pooja"). The cost: a
    first name typed in lower case ("call priya") is sent as it is.

    Each spelling of a name is put back exactly as it was. "Priya Mehta" is `[PERSON_1]` and "PRIYA
    MEHTA" is `[PERSON_1_2]`: same number, so the model can tell it is the same person."""

    def __init__(self, people: Iterable[Person | str] = ()):
        self._to_placeholder: Dict[str, str] = {}
        self._to_value: Dict[str, str] = {}
        self._counts: Dict[str, int] = {}
        self._spellings: Dict[str, List[str]] = {}  # base placeholder -> the spellings seen, in order
        people = [_person(p) for p in people]
        full_names, single, minors = set(), set(), set()
        for p in people:
            for person in _NAME_SPLIT.split(p.name):
                words = _name_words(person)
                full = " ".join(words)
                if len(full) < MIN_NAME_PART:
                    continue
                if len(words) > 1:
                    full_names.add(full)
                for word in words:
                    if len(word) >= MIN_NAME_PART and word.lower() not in NAME_STOPWORDS:
                        single.update(_capitalised(word))
                # A minor's full name blocks the call. Their single first or last name alone is redacted
                # but does not block: "Mehta" may be the parent who signed the contract.
                if p.is_minor:
                    minors.add(full)
        # Full names come first, so they win over the single names inside them.
        parts = ([f"(?i:{_any_of(full_names)})"] if full_names else []) + ([_any_of(single)] if single else [])
        self._names = _whole_words("|".join(parts)) if parts else None
        self._minors = _whole_words(f"(?i:{_any_of(minors)})") if minors else None

    # ------------------------------------------------------------------ text

    def _placeholder(self, kind: str, value: str) -> str:
        if kind == "PERSON":
            norm = " ".join(_name_words(value.lower().replace("’", "'")))
        elif kind in ("EMAIL", "UPI"):
            norm = value.lower()
        else:
            norm = re.sub(r"[^0-9a-z+]", "", value.lower())
        key = f"{kind}:{norm}"
        if key not in self._to_placeholder:
            self._counts[kind] = self._counts.get(kind, 0) + 1
            placeholder = f"[{kind}_{self._counts[kind]}]"
            self._to_placeholder[key] = placeholder
            self._to_value[placeholder] = value
            self._spellings[placeholder] = [value]
        base = self._to_placeholder[key]
        if kind != "PERSON":  # a phone number or email is the same value however it is spaced
            return base
        seen = self._spellings[base]
        if value not in seen:
            seen.append(value)
            self._to_value[f"{base[:-1]}_{len(seen)}]"] = value
        n = seen.index(value)
        return base if n == 0 else f"{base[:-1]}_{n + 1}]"

    def mentions_minor(self, text: str) -> bool:
        return bool(self._minors and text and self._minors.search(text))

    def redact(self, text: str) -> str:
        if not text:
            return text
        for kind, pattern in PATTERNS:
            text = pattern.sub(lambda m, k=kind: self._placeholder(k, m.group(0)), text)
        if self._names:
            text = self._names.sub(lambda m: self._placeholder("PERSON", m.group(0)), text)
        return text

    def restore(self, text: str) -> str:
        if not text or not self._to_value:
            return text
        return PLACEHOLDER.sub(lambda m: self._to_value.get(m.group(0), m.group(0)), text)

    @property
    def count(self) -> int:
        """How many distinct values were replaced so far."""
        return len(self._to_placeholder)

    # ------------------------------------------------------------------ nested data

    def redact_obj(self, obj: Any) -> Any:
        return _walk(obj, self.redact)

    def restore_obj(self, obj: Any) -> Any:
        return _walk(obj, self.restore)

    def check_minors(self, obj: Any, destination: str = "external_ai") -> None:
        """Raises MinorDataBlocked if any text in `obj` names a minor."""
        if not self._minors:
            return
        found: List[bool] = []
        _walk(obj, lambda s: found.append(self.mentions_minor(s)) or s)
        if any(found):
            raise MinorDataBlocked(destination)


def _name_words(name: str) -> List[str]:
    """Split on spacing, dots and hyphens, not on \\w: Hindi vowel signs are not \\w characters."""
    return [w for w in (w.strip("'’\"`:;*") for w in re.split(r"[\s.-]+", name)) if w]


def _any_of(names: Iterable[str]) -> str:
    """A pattern for any of the names, longest first. Words may be joined by any spacing, a hyphen or
    a dot, and either apostrophe ("Kabir  Mehta", "kabir-mehta", "D’Souza")."""
    one = lambda n: r"[\s.-]+".join(re.sub("['’]", "['’]", re.escape(w)) for w in n.split(" "))
    return "|".join(one(n) for n in sorted(names, key=lambda n: (-len(n), n)))


def _whole_words(pattern: str) -> re.Pattern:
    return re.compile(r"(?<!\w)(?:" + pattern + r")(?!\w)")


def _capitalised(word: str) -> set:
    """How a single name is written as a name: "May" and "MAY", but not "may". A register entry typed
    in lower case still gives "May". Scripts without capitals (Hindi) match as they are."""
    forms = {word[:1].upper() + word[1:], word.upper()}
    return forms | {word} if word != word.lower() or word == word.upper() else forms


def _person(p: Person | str) -> Person:
    return Person(p) if isinstance(p, str) else p


def _walk(obj: Any, fn: Callable[[str], str], key: Optional[str] = None) -> Any:
    if key in SKIP_KEYS:
        return obj
    if isinstance(obj, str):
        return fn(obj)
    if isinstance(obj, dict):
        return {k: _walk(v, fn, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_walk(v, fn) for v in obj]
    if isinstance(obj, tuple):
        return tuple(_walk(v, fn) for v in obj)
    return obj


# ---------------------------------------------------------------------- where names come from


def people(store: Any = None) -> List[Person]:
    """Everyone whose name must not reach a cloud model: the people register (COP-100) if the
    store has one, plus clients and vendor contacts. Never raises: a broken workspace means only
    the pattern-based redaction (phones, emails, bank numbers) applies, and a warning is logged."""
    try:
        if store is None:
            from core.workspace.store import WorkspaceStore
            store = WorkspaceStore()
        found: List[Person] = []
        if hasattr(store, "list_people"):  # COP-100 people and consent register
            found += [Person(p.name, bool(getattr(p, "is_minor", False))) for p in store.list_people() if p.name]
        found += [Person(c.name) for c in store.list_clients() if c.name]
        found += [Person(v.contact_name) for v in store.list_vendors() if v.contact_name]
        return found
    except Exception as e:
        log.warning("Could not read names from the workspace for redaction: %s", e)
        return []


# ---------------------------------------------------------------------- the run's redactor

_current: contextvars.ContextVar[Optional[Redactor]] = contextvars.ContextVar("bicholia_redactor", default=None)


def current() -> Optional[Redactor]:
    return _current.get()


@contextmanager
def using(redactor: Optional[Redactor]) -> Iterator[Optional[Redactor]]:
    """Makes `redactor` the one cloud models use inside the block (the graph sets it per run)."""
    token = _current.set(redactor)
    try:
        yield redactor
    finally:
        _current.reset(token)
