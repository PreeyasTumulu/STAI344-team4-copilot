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

from core.privacy.subject import (
    SubjectHook,
    bundle_to_csv,
    clear_hooks,
    erase_event,
    erase_person,
    export_event,
    export_person,
    register_hook,
    unregister_hook,
)

__all__ = [
    "ConsentRequired", "Decision", "DestClass", "EgressDenied", "EgressError", "EgressGate",
    "classify", "consent_prompt", "get_gate",
    "SubjectHook", "bundle_to_csv", "clear_hooks", "erase_event", "erase_person",
    "export_event", "export_person", "register_hook", "unregister_hook",
]
