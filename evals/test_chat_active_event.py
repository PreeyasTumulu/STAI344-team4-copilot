"""COP-91: the event chosen in the header switcher reaches the agent from the Chat page.

The switcher keeps the event's title in `st.session_state["active_event"]`; Chat maps it to the
event ID and passes it to `CopilotGraph.run(..., active_event_id=...)`. The AppTests swap the
cached graph for a recorder, so no model is needed.
"""
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.components import resources  # noqa: E402
from app.components.theme import event_id_for_title  # noqa: E402
from evals.run_evals import graph_runner, run_dataset  # noqa: E402
from evals.test_run_evals import scripted_model  # noqa: E402
from scripts.seed_workspace import seed_workspace  # noqa: E402

CHAT_PAGE = str(ROOT / "app" / "pages" / "1_Chat.py")
NEXUS_TITLE = "Nexus AI Product Launch Gala"


class RecordingGraph:
    """Stands in for the cached CopilotGraph and keeps every run() call."""

    def __init__(self):
        self.runs = []

    def run(self, query, active_event_id=None):
        self.runs.append({"query": query, "active_event_id": active_event_id})
        return {"final_response": "Two payments are due.", "pending_confirmation": None, "error": None,
                "tool_results": [], "metrics": {}, "thread_id": "t1"}


@pytest.fixture
def recording_graph(monkeypatch):
    graph = RecordingGraph()
    fake_client = SimpleNamespace(model="test-model", check_health=lambda: {"status": "OFFLINE"})
    monkeypatch.setattr(resources, "get_graph", lambda: graph)
    monkeypatch.setattr(resources, "get_client", lambda: fake_client)
    return graph


@pytest.fixture
def seeded_data_dir(tmp_path, monkeypatch):
    seed_workspace(str(tmp_path / "bicholia.db"))
    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path))
    return tmp_path


def _ask(at: AppTest, prompt: str) -> AppTest:
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    at.chat_input[0].set_value(prompt).run()
    assert not at.exception, [e.message for e in at.exception]
    return at


# ------------------------------------------------------------------ title -> ID


def test_event_id_for_title():
    events = [SimpleNamespace(id="evt_a", title="A wedding"), SimpleNamespace(id="evt_b", title="B gala")]
    assert event_id_for_title(events, "B gala") == "evt_b"
    assert event_id_for_title(events, "(no events yet)") is None
    assert event_id_for_title(events, None) is None
    assert event_id_for_title([], "B gala") is None


# ------------------------------------------------------------------ Chat page hand-over


def test_chat_passes_the_switcher_event_to_the_agent(seeded_data_dir, recording_graph):
    at = AppTest.from_file(CHAT_PAGE, default_timeout=30)
    at.session_state["active_event"] = NEXUS_TITLE  # chosen on another page, e.g. Today
    _ask(at, "What's pending?")

    assert recording_graph.runs == [{"query": "What's pending?", "active_event_id": "evt_nexus_gala"}]
    assert at.selectbox(key="active_event").value == NEXUS_TITLE  # the choice survived the page change


def test_chat_follows_a_new_switcher_choice(seeded_data_dir, recording_graph):
    at = AppTest.from_file(CHAT_PAGE, default_timeout=30).run()
    at.selectbox(key="active_event").set_value("Mehta Royal Wedding").run()
    _ask(at, "What's pending?")

    assert recording_graph.runs[-1]["active_event_id"] == "evt_mehta_wedding"


def test_chat_with_no_events_passes_none(tmp_path, monkeypatch, recording_graph):
    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path))  # empty workspace
    _ask(AppTest.from_file(CHAT_PAGE, default_timeout=30), "Hello")

    assert recording_graph.runs == [{"query": "Hello", "active_event_id": None}]


# ------------------------------------------------------------------ eval runner


def test_eval_case_can_set_an_active_event(tmp_path):
    """A case with "active_event_id" runs as if that event were chosen in the switcher; the tool's
    missing event_id is filled from it. Cases without one (all of planner_tools) run as before."""
    dataset = tmp_path / "active.jsonl"
    dataset.write_text("\n".join(json.dumps(c) for c in [
        {"id": "active-001", "input": "Add a task: confirm the DJ.", "active_event_id": "evt_nexus_gala",
         "expected_tool": "add_task", "expected_args": {"event_id": "evt_nexus_gala"}},
        {"id": "active-002", "input": "Add a task: confirm the DJ."},
    ]) + "\n")
    model = scripted_model({"DJ": (("add_task", {"title": "Confirm the DJ"}), "Done.")})
    with_event, without_event = run_dataset(str(dataset), graph_runner(None, model=model), progress=False)

    assert with_event.passed, with_event.failures
    assert with_event.tool_calls[0]["args"]["event_id"] == "evt_nexus_gala"
    # No active event: add_task needs an event_id, so the call fails validation and nothing waits.
    assert without_event.tool_calls[0]["error"] is True


def test_active_event_line_names_the_open_event():
    from types import SimpleNamespace
    from core.graph.graph import active_event_line
    events = [SimpleNamespace(id="evt_mehta_wedding", title="Mehta Royal Wedding")]
    line = active_event_line(events, "evt_mehta_wedding")
    assert "Mehta Royal Wedding" in line and "evt_mehta_wedding" in line
    assert active_event_line(events, None) == ""
    assert "evt_unknown" in active_event_line(events, "evt_unknown")  # still usable if the title is missing
