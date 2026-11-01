from typing import TypedDict, List, Dict, Any, Optional

class AgentState(TypedDict):
    """Shared state dictionary representing the lifecycle of an agent execution."""
    query: str
    messages: List[Dict[str, Any]]
    tool_calls: List[Dict[str, Any]]
    tool_results: List[Dict[str, Any]]
    final_response: Optional[str]
    step_count: int
    max_steps: int
    metrics: Dict[str, Any]
    error: Optional[str]
