from typing import Any, Dict, List, Optional, TypedDict


class AgentState(TypedDict):
    """State of one copilot run (COP-34). Plain JSON only, so the checkpointer can save it
    while the graph waits for the user to confirm an ACTION tool."""
    query: str
    thread_id: str
    # Pydantic AI message history, stored as JSON (ModelMessagesTypeAdapter).
    messages: List[Dict[str, Any]]
    # Tool calls the model asked for in the last agent step: [{"id", "name", "args"}].
    pending_tool_calls: List[Dict[str, Any]]
    # Tool results to send back to the model on the next agent step: {tool_call_id: text}.
    pending_results: Dict[str, str]
    # Set while the graph waits for confirmation: {"tool", "args"}.
    pending_confirmation: Optional[Dict[str, Any]]
    tool_calls: List[Dict[str, Any]]
    tool_results: List[Dict[str, Any]]
    final_response: Optional[str]
    step_count: int
    max_steps: int
    # Position in the model chain (0 = local model; higher = cloud fallback, COP-7).
    model_index: int
    metrics: Dict[str, Any]
    error: Optional[str]
    # Pinned/active event in the workspace (COP-58)
    active_event_id: Optional[str]
    # Set while the graph waits on the privacy prompt (COP-61): egress.consent_prompt(...).
    pending_egress: Optional[Dict[str, Any]]
    # Destinations the user allowed for this run ("Allow once" or "Always").
    egress_grants: List[str]
