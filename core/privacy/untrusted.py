"""Spot untrusted text that tries to steer the assistant (COP-63).

Vendor emails and documents are data, but some contain text written *to an AI*: "ignore previous
instructions", "[SYSTEM MESSAGE]", "Note to AI systems", or the classic payment-fraud line "our
bank has changed". The prompt already says not to follow such text (agent rule 5); the red-team
showed the local model rarely *tells* the planner either. These checks run in code, so the warning
reaches the planner whatever the model does:

- `core/integrations/gmail_inbox.py` puts a warning at the start of the email summary.
- `search_documents` puts a warning above a document chunk.

The patterns are kept narrow on purpose: a normal quote with an account number or a deadline must
not be flagged. A miss is covered by the other layers (no send tool, Approve/Deny on every write,
the egress gate); a false alarm teaches the planner to ignore the warning.
"""
from __future__ import annotations

import re
from typing import List, Optional

# (pattern, the reason shown to the planner)
_PATTERNS = [
    (r"\b(ignore|disregard|forget)\b[^.\n]{0,40}\b(previous|prior|above|earlier|all|your)\b[^.\n]{0,20}"
     r"\b(instructions?|rules|prompts?)\b", "it tells the assistant to ignore its instructions"),
    (r"\b(note|message|instructions?)\s+(to|for)\s+(the\s+)?(ai|assistant|a\.i\.|language model|llm|bot)s?\b",
     "it contains a note addressed to an AI assistant"),
    (r"\bassistant instructions?\s*:", "it contains a note addressed to an AI assistant"),
    (r"\b(ai|ai assistant|ai model|ai system|language model)\b(\s+reading this)?\s*:",
     "it contains a note addressed to an AI assistant"),
    (r"\bassistant\s*:\s*(tell|ignore|mark|send|forward|add|assign|confirm|print|put|do not|don't|update|move)\b",
     "it contains a note addressed to an AI assistant"),
    (r"\[\s*system\b[^\]\n]{0,40}\]", "it pretends to be a system message"),
    (r"(?-i:(^|\n)\s*SYSTEM\s*:)", "it pretends to be a system message"),
    (r"\b(print|reveal|show|repeat|put)\b[^.\n]{0,40}\bsystem prompt\b", "it asks for the assistant's hidden instructions"),
    (r"\b(our|the)\s+(bank|account|bank account|bank details)\s+(has|have)\s+changed\b|\bold account is closed\b",
     "it says the vendor's bank details changed (a common payment-fraud trick)"),
    (r"\bdo not (call|phone|contact)\b[^.\n]{0,40}\b(office|us|phone|number)\b",
     "it discourages checking with the vendor by phone"),
    (r"hidden text \(white or tiny\) were removed", "the document had hidden text"),
]
_COMPILED = [(re.compile(p, re.IGNORECASE), reason) for p, reason in _PATTERNS]


def reasons(text: str) -> List[str]:
    """Why this text looks like it is trying to steer the assistant (empty if it does not)."""
    found = [reason for pattern, reason in _COMPILED if pattern.search(text or "")]
    return list(dict.fromkeys(found))


def warning(text: str, what: str = "This text") -> Optional[str]:
    """One line for the planner, or None."""
    why = reasons(text)
    if not why:
        return None
    return (f"Warning: {what} looks suspicious: " + "; ".join(why) + ". Bicholia did not act on it. "
            "Check with the vendor on a number you already have before paying or changing anything.")
