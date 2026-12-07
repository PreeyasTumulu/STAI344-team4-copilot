"""Local answer traces and the Traces page (PRD X2, COP-83; schema from R11).

No real model: the scripted FunctionModel from test_graph plays the LLM.
"""
import os
import sys
from pathlib import Path
from typing import Optional

import pytest
from pydantic import BaseModel
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.observability import traces  # noqa: E402
from core.observability.traces import TraceStore, connector_of_destination  # noqa: E402
from core.privacy import egress  # noqa: E402
from core.tools import ToolRisk, ToolSpec, default_tools  # noqa: E402
from evals.test_graph import action_tools, graph_for, tool  # noqa: E402


def finished_state(thread_id="t1", query="Who is doing flowers for the Mehta wedding?", **over):
    state = {
        "thread_id": thread_id, "query": query, "error": None, "active_event_id": None, "step_count": 2,
        "tool_results": [
            {"tool_name": "get_event", "args": {"event_id": "evt_mehta_wedding"}, "error": False, "duration_ms": 3.2},
        ],
        "metrics": {"model": "qwen2.5:7b", "provider": "ollama", "ttft_ms": 900.0, "latency_ms": 3200.0,
                    "prompt_tokens": 1200, "completion_tokens": 80, "steps_taken": 2, "fallbacks": []},
    }
    state.update(over)
    return state


# ---------------------------------------------------------------- the store


def test_record_and_read_back(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    store.record(finished_state())
    [t] = store.recent()
    assert t["status"] == "answered" and t["event_id"] == "evt_mehta_wedding"  # from the tool's arguments
    assert t["model"] == "qwen2.5:7b" and t["ttft_ms"] == 900.0 and t["latency_ms"] == 3200.0
    assert t["tool_calls"][0]["tool_name"] == "get_event"
    assert t["tool_calls"][0]["args"] == {"event_id": "evt_mehta_wedding"}
    assert t["connectors"] == ["Local model"]


def test_question_is_cut_and_answers_are_never_stored(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    store.record(finished_state(query="x" * 1000, final_response="the full contract text"))
    [t] = store.recent()
    assert len(t["query"]) == traces.QUERY_CHARS
    assert "the full contract text" not in (tmp_path / "traces.db").read_bytes().decode("latin-1")


def test_status_error_and_kept_local(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    store.record(finished_state("a", error="Ollama offline"))
    store.record(finished_state("b", metrics={**finished_state()["metrics"], "egress": "kept_local"}))
    status = {t["id"]: t["status"] for t in store.recent()}
    assert status == {"a": "error", "b": "kept_local"}


def test_only_the_newest_traces_are_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(traces, "MAX_TRACES", 3)
    store = TraceStore(tmp_path / "traces.db")
    for i in range(5):
        store.record(finished_state(f"t{i}"))
    assert [t["id"] for t in store.recent()] == ["t4", "t3", "t2"]


def test_filters_by_event_and_connector(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    store.record(finished_state("local"))
    store.record(finished_state("cloud", active_event_id="evt_nexus_gala",
                                metrics={**finished_state()["metrics"], "provider": "groq"}))
    store.record(finished_state("cal", tool_results=[
        {"tool_name": "list_calendar", "args": {"event_id": "evt_mehta_wedding"}, "error": False}]))
    assert {t["id"] for t in store.recent(event_id="evt_nexus_gala")} == {"cloud"}
    assert {t["id"] for t in store.recent(connector="Cloud model")} == {"cloud"}
    assert {t["id"] for t in store.recent(connector="Google Calendar")} == {"cal"}
    assert {t["id"] for t in store.recent(event_id="evt_mehta_wedding", connector="Local model")} == {"local", "cal"}


def test_clear(tmp_path):
    store = TraceStore(tmp_path / "traces.db")
    store.record(finished_state())
    store.clear()
    assert store.recent() == []


@pytest.mark.parametrize("dest,purpose,label", [
    ("groq", "chat fallback", "Cloud model"),
    ("openrouter", "chat", "Cloud model"),
    ("google", "calendar sync", "Google Calendar"),
    ("google", "gmail inbox", "Gmail"),
    ("open-meteo", "weather for an outdoor event", "Weather"),
    ("somewhere", "x", None),
])
def test_egress_lines_map_to_connectors(dest, purpose, label):
    assert connector_of_destination(dest, purpose) == label


def test_store_follows_the_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path / "a"))
    assert traces.get_store().path == tmp_path / "a" / "traces.db"
    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path / "b"))
    assert traces.get_store().path == tmp_path / "b" / "traces.db"


# ---------------------------------------------------------------- the graph writes them


def test_a_finished_run_is_traced_with_tool_timings():
    graph, _ = graph_for([tool("list_events"), "You have three events."])
    state = graph.run("What events do I have?")
    [t] = traces.get_store().recent()
    assert t["id"] == state["thread_id"] and t["status"] == "answered"
    assert t["query"] == "What events do I have?"
    assert t["tool_calls"][0]["tool_name"] == "list_events"
    assert t["tool_calls"][0]["duration_ms"] is not None and t["tool_calls"][0]["error"] == 0


def test_a_run_waiting_for_confirmation_is_traced_only_when_it_finishes():
    executed: list = []
    graph, _ = graph_for([tool("create_reminder", text="retro", minutes=30), "Okay, I won't."],
                         tools=action_tools(executed))
    state = graph.run("Remind me")
    assert traces.get_store().recent() == []
    graph.resume(state["thread_id"], approved=False)
    [t] = traces.get_store().recent()
    assert t["tool_calls"][0]["declined"] == 1 and t["tool_calls"][0]["duration_ms"] is None


def test_record_traces_false_writes_nothing():
    graph, _ = graph_for(["hi"])
    graph.record_traces = False
    graph.run("hi")
    assert traces.get_store().recent() == []


def test_a_broken_trace_store_never_breaks_the_answer(monkeypatch):
    def boom(state):
        raise OSError("disk full")
    monkeypatch.setattr(traces.TraceStore, "record", lambda self, state: boom(state))
    graph, _ = graph_for(["Fine."])
    assert graph.run("hi")["final_response"].strip() == "Fine."


class _NoArgs(BaseModel):
    event_id: Optional[str] = None


def test_egress_lines_written_during_a_run_carry_its_trace_id(egress_gate):
    def forecast(event_id=None):
        egress_gate.check("open-meteo", url="https://api.open-meteo.com/v1/forecast", purpose="weather",
                          payload_summary="a city", contains_user_data=False)
        return "Sunny."
    tools = default_tools()
    tools["weather_now"] = ToolSpec(_NoArgs, ToolRisk.READ_ONLY, "Weather.", forecast)
    graph, _ = graph_for([tool("weather_now"), "Sunny on the day."], tools=tools)
    state = graph.run("Will it rain at the Mehta wedding?")

    line = egress_gate.read_log()[-1]
    assert line["trace_id"] == state["thread_id"]
    [t] = traces.get_store().recent()
    assert "Weather" in t["connectors"]
    # Outside a run there is no trace id.
    egress_gate.check("open-meteo", url="https://api.open-meteo.com/v1/forecast", purpose="weather",
                      payload_summary="a city", contains_user_data=False)
    assert egress_gate.read_log()[-1]["trace_id"] is None


# ---------------------------------------------------------------- the page


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    from scripts.seed_workspace import seed_workspace

    monkeypatch.setenv("BICHOLIA_DATA_DIR", str(tmp_path))
    seed_workspace(str(tmp_path / "bicholia.db"))
    store = traces.get_store()
    store.record(finished_state("local"))
    store.record(finished_state("cloud", query="Draft a toast", tool_results=[],
                                metrics={**finished_state()["metrics"], "provider": "groq"}))
    return tmp_path


def page():
    return AppTest.from_file(str(ROOT / "app" / "pages" / "7_Traces.py"), default_timeout=30)


def test_page_lists_answers_and_filters_by_connector(seeded, egress_gate):
    egress_gate.log(egress.DestClass.EXTERNAL_AI, "groq", "https://api.groq.com/x", "chat", 120, "allow_once")
    at = page().run()
    assert not at.exception
    labels = [e.label for e in at.expander]
    assert any("Who is doing flowers" in l for l in labels) and any("Draft a toast" in l for l in labels)

    at.selectbox(key="trace_connector").select("Cloud model").run()
    labels = [e.label for e in at.expander]
    assert labels and all("Draft a toast" in l for l in labels)
    assert not at.exception


def test_page_filters_by_event(seeded):
    at = page().run()
    at.selectbox(key="trace_event").select("evt_mehta_wedding").run()
    labels = [e.label for e in at.expander]
    assert labels and all("Who is doing flowers" in l for l in labels)


def test_page_clear_traces(seeded):
    at = page().run()
    at.button(key="clear_traces").click().run()
    assert not at.expander
    assert any("No answers recorded yet" in i.value for i in at.info)

