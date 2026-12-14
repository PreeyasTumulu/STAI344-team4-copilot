"""Name/ID resolution helpers for Bicholia workspace entities (COP-116).

Allows agent tools to accept either canonical IDs (e.g. 'ven_rosa_florals') or human names
(e.g. 'Rosa Florals', 'Rosa Florals quote', 'Fairmont') using exact -> substring -> fuzzy
matching. Returns (resolved_entity, None) on an unambiguous exact or substring match, or (None, error_message)
with a clear 'Which one?' prompt when unknown or ambiguous.
"""
from __future__ import annotations

import difflib
from typing import Callable, List, Optional, Sequence, Tuple, TypeVar

from core.workspace.models import Assignment, Event, Vendor
from core.workspace.store import WorkspaceStore

T = TypeVar("T")


def _fuzzy_pick(
    query: str,
    items: Sequence[T],
    label_fn: Callable[[T], str],
    id_fn: Callable[[T], str],
    cutoff: float = 0.6,
) -> List[Tuple[float, T]]:
    q = query.strip().lower()
    if not q:
        return []
    scored: List[Tuple[float, T]] = []
    for item in items:
        label = label_fn(item).lower()
        item_id = id_fn(item).lower()
        score = max(
            difflib.SequenceMatcher(None, q, label).ratio(),
            difflib.SequenceMatcher(None, q, item_id).ratio(),
        )
        # Boost when query words are prefix/close matches to words in label
        words = label.replace("&", " ").split()
        if any(difflib.SequenceMatcher(None, q, w).ratio() >= 0.8 for w in words):
            score = max(score, 0.78)
        if score >= cutoff:
            scored.append((score, item))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    return scored


def _has_words(query: str, label: str) -> bool:
    words = query.lower().split()
    return bool(words) and set(words) <= set(label.lower().replace("&", " ").split())


def _pick_or_disambiguate(
    entity_label: str,
    query: str,
    candidates: Sequence[T],
    exact_matches: Sequence[T],
    substr_matches: Sequence[T],
    label_fn: Callable[[T], str],
    format_fn: Callable[[T], str],
    strict: bool = False,
) -> Tuple[Optional[T], Optional[str]]:
    if len(exact_matches) == 1:
        return exact_matches[0], None
    if len(exact_matches) > 1:
        options = "; ".join(format_fn(c) for c in exact_matches[:5])
        return None, f"Error: Multiple {entity_label}s match '{query}'. Which one? {options}"

    if len(substr_matches) == 1:
        return substr_matches[0], None
    if len(substr_matches) > 1:
        options = "; ".join(format_fn(c) for c in substr_matches[:5])
        return None, f"Error: Multiple {entity_label}s match '{query}'. Which one? {options}"

    fuzzy = _fuzzy_pick(query, candidates, label_fn, lambda x: getattr(x, "id", ""))
    if fuzzy:
        top_score, top_item = fuzzy[0]
        runner_up = fuzzy[1][0] if len(fuzzy) > 1 else 0.0
        # A tool that changes data (strict) never takes a fuzzy match: "Kapoor Wedding" is close
        # to "Mehta Royal Wedding". It asks instead.
        if not strict and (len(fuzzy) == 1 or (top_score >= 0.75 and (top_score - runner_up) >= 0.12)):
            return top_item, None
        options = "; ".join(format_fn(item) for _, item in fuzzy[:5])
        return None, f"Error: No single {entity_label} matches '{query}'. Which one? {options}"

    if candidates:
        available = "; ".join(format_fn(c) for c in list(candidates)[:5])
        more = f" (and {len(candidates) - 5} more)" if len(candidates) > 5 else ""
        return None, f"Error: {entity_label.capitalize()} '{query}' not found. Which one did you mean? {available}{more}"
    return None, f"Error: {entity_label.capitalize()} '{query}' not found."


def resolve_event(store: WorkspaceStore, ref: str, strict: bool = False) -> Tuple[Optional[Event], Optional[str]]:
    """Resolve an event ID or title/name to an Event or return a 'Which one?' prompt."""
    q = (ref or "").strip()
    if not q:
        return None, "Error: Event reference is empty. Which event?"
    direct = store.get_event(q)
    if direct:
        return direct, None

    events = store.list_events()
    q_low = q.lower()
    exact = [e for e in events if e.title.lower() == q_low]
    substr = [e for e in events if q_low in e.title.lower() or q_low in e.id.lower() or q_low.replace(" ", "_") in e.id.lower() or _has_words(q, e.title)]
    return _pick_or_disambiguate(
        entity_label="event",
        query=q,
        candidates=events,
        exact_matches=exact,
        substr_matches=substr,
        label_fn=lambda e: e.title,
        format_fn=lambda e: f"[{e.id}] {e.title}",
        strict=strict,
    )


def resolve_vendor(store: WorkspaceStore, ref: str, strict: bool = False) -> Tuple[Optional[Vendor], Optional[str]]:
    """Resolve a vendor ID or name (exact -> substring -> fuzzy) to a Vendor or ask 'Which one?'."""
    q = (ref or "").strip()
    if not q:
        return None, "Error: Vendor reference is empty. Which vendor?"
    direct = store.get_vendor(q)
    if direct:
        return direct, None

    vendors = store.list_vendors()
    q_low = q.lower()
    exact = [v for v in vendors if v.name.lower() == q_low]
    substr = [v for v in vendors if q_low in v.name.lower() or q_low in v.id.lower() or _has_words(q, v.name)]
    return _pick_or_disambiguate(
        entity_label="vendor",
        query=q,
        candidates=vendors,
        exact_matches=exact,
        substr_matches=substr,
        label_fn=lambda v: v.name,
        format_fn=lambda v: f"[{v.id}] {v.name} ({v.category.value})",
        strict=strict,
    )


def resolve_assignment(
    store: WorkspaceStore,
    ref: str,
    event_id: Optional[str] = None,
    strict: bool = False,
) -> Tuple[Optional[Assignment], Optional[str]]:
    """Resolve an assignment ID, vendor name, or role string to an Assignment or ask 'Which one?'."""
    q = (ref or "").strip()
    if not q:
        return None, "Error: Assignment reference is empty. Which assignment?"
    direct = store.get_assignment(q)
    if direct:
        return direct, None

    events = [store.get_event(event_id)] if event_id else store.list_events()
    assignments: List[Assignment] = []
    for evt in events:
        if evt:
            assignments.extend(store.list_assignments(event_id=evt.id))

    vendor_map = {v.id: v for v in store.list_vendors()}
    event_map = {e.id: e for e in store.list_events()}

    def _label(a: Assignment) -> str:
        v = vendor_map.get(a.vendor_id)
        e = event_map.get(a.event_id)
        vname = v.name if v else a.vendor_id
        etitle = e.title if e else a.event_id
        role = a.role or ""
        return f"{vname} {role} {etitle}".strip()

    def _fmt(a: Assignment) -> str:
        v = vendor_map.get(a.vendor_id)
        e = event_map.get(a.event_id)
        vname = v.name if v else a.vendor_id
        etitle = e.title if e else a.event_id
        return f"[{a.id}] {vname} on {etitle} ({a.status.value})"

    q_low = q.lower()
    exact = [
        a for a in assignments
        if (vendor_map.get(a.vendor_id) and vendor_map[a.vendor_id].name.lower() == q_low)
        or (a.role and a.role.lower() == q_low)
        or a.vendor_id.lower() == q_low
    ]
    substr = [
        a for a in assignments
        if q_low in _label(a).lower() or q_low in a.id.lower() or q_low in a.vendor_id.lower()
        or _has_words(q, _label(a))
    ]
    return _pick_or_disambiguate(
        entity_label="assignment",
        query=q,
        candidates=assignments,
        exact_matches=exact,
        substr_matches=substr,
        label_fn=_label,
        format_fn=_fmt,
        strict=strict,
    )
