"""Privacy layer (COP-61): the egress gate, consent store and audit log. See egress.py."""
from core.privacy.egress import (
    ConsentRequired,
    Decision,
    DestClass,
    EgressDenied,
    EgressError,
    EgressGate,
    classify,
    consent_prompt,
    get_gate,
)

__all__ = [
    "ConsentRequired", "Decision", "DestClass", "EgressDenied", "EgressError", "EgressGate",
    "classify", "consent_prompt", "get_gate",
]
