"""COP-96: personal data is redacted before any cloud AI call and restored in the answer (DPDP s4, s9, s16).

Covers the redactor itself, the agent's cloud model (the real OpenAI-compatible request body, built by
pydantic-ai and sent through a mock transport with the egress gate's hooks), the privacy prompt's
preview, minors, and the plain cloud client.
"""
import json
from unittest.mock import MagicMock, patch

import httpx
import pytest
from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.function import DeltaToolCall, FunctionModel

from core.config import AppSettings
from core.graph import CopilotGraph
from core.llm import GroqClient
from core.llm.agent_model import RedactingModel, build_agent_model
from core.privacy import egress
from core.privacy.redact import MinorDataBlocked, Person, Redactor, people
from core.tools import ToolRisk, ToolSpec
from core.workspace.models import Client, Vendor
from core.workspace.store import WorkspaceStore
from evals.test_egress import failing_ollama

PEOPLE = [Person("Priya Mehta"), Person("Ramesh Kumar"), Person("Aarav Mehta", is_minor=True)]
RAW = ["Priya Mehta", "Priya", "Ramesh Kumar", "+91 98765 43210", "9876543210", "priya.m@gmail.com",
       "priya@okaxis", "HDFC0001234", "123456789012"]
QUESTION = ("Draft a reminder to Priya Mehta (+91 98765 43210, priya.m@gmail.com): pay the caterer "
            "to priya@okaxis or a/c 123456789012, IFSC HDFC0001234. Ramesh Kumar is on 9876543210.")


def settings():
    return AppSettings(_env_file=None, CLOUD_ENABLED=True, GROQ_API_KEY="k", RATE_LIMIT_PER_MINUTE=100)


# ------------------------------------------------------------------ the redactor


def test_every_kind_is_replaced_and_restored():
    r = Redactor(PEOPLE)
    out = r.redact(QUESTION)
    for raw in RAW:
        assert raw not in out, raw
    assert "[PERSON_1]" in out and "[PHONE_1]" in out and "[EMAIL_1]" in out
    assert "[UPI_1]" in out and "[ACCOUNT_1]" in out and "[IFSC_1]" in out
    assert r.restore(out) == QUESTION


def test_same_value_same_placeholder_across_calls():
    r = Redactor(PEOPLE)
    first, second = r.redact("Call Priya Mehta"), r.redact("PRIYA MEHTA said yes; call 98765-43210")
    assert first == "Call [PERSON_1]"
    assert second.startswith("[PERSON_1_2] said yes")  # same person, her name spelled another way
    assert r.restore(f"{first} / {second}").startswith("Call Priya Mehta / PRIYA MEHTA said yes")
    assert r.redact("9876543210") == r.redact("98765 43210") == "[PHONE_1]"  # spacing doesn't matter


def test_first_or_last_name_alone_is_redacted_but_short_parts_are_not():
    r = Redactor([Person("Om Prakash")])
    assert r.redact("Prakash called") == "[PERSON_1] called"
    assert r.redact("Om called") == "Om called"  # 2 letters: too many false hits


def test_names_that_are_everyday_words_are_hidden_only_when_capitalised():  # review of PR #77
    r = Redactor([Person("May Lin"), Person("Dev Sharma"), Person("diya kapoor")])
    text = "You may book Dev for May 20. The dev build is ready. Light a diya; Diya will call."
    out = r.redact(text)
    assert out == ("You may book [PERSON_1] for [PERSON_2] 20. The dev build is ready. "
                   "Light a diya; [PERSON_3] will call.")
    assert r.restore(out) == text


def test_full_names_are_hidden_in_any_case_and_each_spelling_comes_back():
    r = Redactor([Person("May Lin")])
    text = "may lin, MAY LIN and May Lin"
    out = r.redact(text)
    assert "lin" not in out.lower()
    assert r.restore(out) == text
    assert r.count == 1  # one person, three spellings


def test_ordinary_planner_text_is_left_alone():
    text = "Budget ₹150000 for evt_mehta_wedding on 2026-12-20 at 18:30, 250 guests, ref INV-2041."
    assert Redactor(PEOPLE).redact(text) == text


@pytest.mark.parametrize("text", [
    "95 guests on 2026-12-20, setup 8.12.2026 at 10:00",
    "Meet at the hotel lobby. The menu is on menu.com",
    "Total 9,60,000, then 6500000 in 2025 2026",
    "Rs 85000 for 400 plates",
])
def test_dates_amounts_and_prose_are_left_alone(text):  # COP-111 widened the patterns
    assert Redactor(PEOPLE).redact(text) == text


def test_hindi_names_and_names_inside_a_company_name_are_redacted():
    r = Redactor([Person("प्रिया मेहता"), Person("Nexus Innovations Ltd (Rajiv Sen)")])
    assert r.redact("प्रिया मेहता को फोन करें") == "[PERSON_1] को फोन करें"
    assert r.redact("Call Rajiv Sen") == "Call [PERSON_2]"
    assert r.redact("a Pvt Ltd firm") == "a Pvt Ltd firm"


def test_unknown_placeholders_are_left_as_they_are():
    assert Redactor(PEOPLE).restore("[PERSON_9] and [PHONE_3]") == "[PERSON_9] and [PHONE_3]"


def test_minor_full_name_is_detected_case_insensitively():
    r = Redactor(PEOPLE)
    assert r.mentions_minor("cake for aarav mehta")
    assert not r.mentions_minor("Mehta wedding")  # a surname alone may be the parent
    with pytest.raises(MinorDataBlocked):
        r.check_minors({"messages": [{"content": "Aarav Mehta's allergy"}]})


def test_people_come_from_clients_and_vendor_contacts(tmp_path):
    store = WorkspaceStore(str(tmp_path / "w.db"))
    store.create_client(Client(name="Priya Mehta", phone="9876543210"))
    store.create_vendor(Vendor(name="Sharma Caterers", contact_name="Ramesh Kumar"))
    assert {p.name for p in people(store)} == {"Priya Mehta", "Ramesh Kumar"}


def test_people_never_raises():
    broken = MagicMock()
    broken.list_clients.side_effect = RuntimeError("locked")
    del broken.list_people
    assert people(broken) == []


# ------------------------------------------------------------------ the agent's cloud model


def openai_sse(*texts):
    chunks = [{"id": "c", "object": "chat.completion.chunk", "created": 0, "model": "gpt-oss",
               "choices": [{"index": 0, "delta": {"role": "assistant", "content": t}, "finish_reason": None}]}
              for t in texts]
    chunks.append({"id": "c", "object": "chat.completion.chunk", "created": 0, "model": "gpt-oss",
                   "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
                   "usage": {"prompt_tokens": 50, "completion_tokens": 9, "total_tokens": 59}})
    body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    return body.encode()


def recording_groq(sent, reply):
    """GroqClient + the real OpenAI chat model, sent through a mock transport with the gate's hooks."""
    client = GroqClient(settings=settings(), enabled=True)

    def handler(request: httpx.Request):
        sent.append(request.content.decode())
        return httpx.Response(200, content=openai_sse(*reply), headers={"content-type": "text/event-stream"})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler),
                             event_hooks=egress.httpx_event_hooks("groq", "chat"))
    return client, build_agent_model(client, http_client=http)


def cloud_graph(sent, reply, people_list=PEOPLE, **kw):
    ollama, ollama_model = failing_ollama()
    return CopilotGraph(client=ollama, model=ollama_model, fallbacks=[recording_groq(sent, reply)],
                        tools={}, people=lambda: people_list, record_traces=False, **kw)


def test_cloud_models_are_wrapped_and_local_ones_are_not():
    graph = cloud_graph([], ["ok"])
    assert not isinstance(graph.chain[0][1], RedactingModel)
    assert isinstance(graph.chain[1][1], RedactingModel)


def test_privacy_prompt_shows_exactly_the_redacted_question(egress_gate):
    sent = []
    state = cloud_graph(sent, ["ok"]).run(QUESTION)

    ask = state["pending_confirmation"]
    assert ask["kind"] == "egress"
    preview = ask["redacted_preview"]
    for raw in RAW:
        assert raw not in preview, raw
    assert preview.startswith("Draft a reminder to [PERSON_1] ([PHONE_1], [EMAIL_1])")
    assert sent == []  # nothing goes out before the answer


def test_no_raw_value_reaches_the_request_or_the_egress_log_and_the_answer_is_restored(egress_gate):
    sent = []
    graph = cloud_graph(sent, ["Hi [PERSON_1], please pay ", "to [UPI_1] today. Call [PHONE_1]."])
    paused = graph.run(QUESTION)
    preview = paused["pending_confirmation"]["redacted_preview"]
    state = graph.resume(paused["thread_id"], "allow_once")

    assert len(sent) == 1
    body = json.loads(sent[0])
    user_text = next(m["content"] for m in body["messages"] if m["role"] == "user")
    assert user_text == preview  # the preview was exactly what was sent
    for raw in RAW:
        assert raw not in sent[0], raw
    log_text = egress_gate.log_path.read_text()
    assert '"decision": "allow_once"' in log_text
    for raw in RAW:
        assert raw not in log_text, raw

    assert state["final_response"] == "Hi Priya Mehta, please pay to priya@okaxis today. Call +91 98765 43210."
    assert state["metrics"]["redacted"] >= 7
    assert graph._redactors == {}  # the mapping is dropped when the run ends


def test_tool_arguments_come_back_with_real_values(egress_gate):
    egress_gate.record("groq", "always")
    seen = {}
    tools = {"add_note": ToolSpec(
        description="Add a note", risk=ToolRisk.READ_ONLY,
        schema=_note_schema(), func=lambda text: seen.setdefault("text", text) and "Saved.")}
    received = []

    async def stream(messages, info):
        received.append(json.dumps([[getattr(p, "content", "") for p in m.parts] for m in messages], default=str))
        if any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts):
            yield "Noted for [PERSON_1]."
        else:
            yield {0: DeltaToolCall(name="add_note", json_args='{"text": "Call [PERSON_1]"}', tool_call_id="t1")}

    ollama, ollama_model = failing_ollama()
    groq = GroqClient(settings=settings(), enabled=True)
    graph = CopilotGraph(client=ollama, model=ollama_model, tools=tools, record_traces=False,
                         fallbacks=[(groq, FunctionModel(stream_function=stream, model_name="m"))],
                         people=lambda: PEOPLE)
    state = graph.run("Note: call Priya Mehta tomorrow")

    assert seen["text"] == "Call Priya Mehta"  # the tool ran with the real name
    assert state["final_response"] == "Noted for Priya Mehta."
    assert all("Priya" not in r for r in received)  # neither step sent the name


def _note_schema():
    from pydantic import BaseModel

    class NoteArgs(BaseModel):
        text: str

    return NoteArgs


def test_a_minor_is_never_sent_not_even_redacted(egress_gate):
    egress_gate.record("groq", "always")
    sent = []
    state = cloud_graph(sent, ["ok"]).run("Aarav Mehta is allergic to nuts, tell the caterer")

    assert sent == []
    assert state["pending_confirmation"] is None
    assert "marked as a minor" in state["final_response"]


def test_local_model_sees_the_real_text(egress_gate):
    received = []

    async def stream(messages, info):
        received.append(str(messages))
        yield "ok"

    graph = CopilotGraph(model=FunctionModel(stream_function=stream, model_name="local"), tools={},
                         people=lambda: PEOPLE, record_traces=False)
    graph.run("Call Priya Mehta")
    assert "Priya Mehta" in received[0]


# ------------------------------------------------------------------ the plain cloud client


def test_generate_sends_redacted_text_and_restores_the_answer(egress_gate, monkeypatch):
    egress_gate.record("groq", "always")
    monkeypatch.setattr("core.privacy.redact.people", lambda store=None: PEOPLE)
    response = MagicMock(status_code=200, headers={})
    response.iter_lines.return_value = iter([
        b'data: {"choices": [{"delta": {"content": "Sent to [EMAIL_1]."}}]}', b"data: [DONE]"])
    with patch("requests.post", return_value=response) as post:
        res = GroqClient(settings=settings()).generate(QUESTION, "You help Priya Mehta's planner.")

    sent = json.dumps(post.call_args.kwargs["json"])
    for raw in RAW:
        assert raw not in sent, raw
    assert res["ok"] and res["text"] == "Sent to priya.m@gmail.com."


def test_generate_refuses_a_minor(egress_gate, monkeypatch):
    egress_gate.record("groq", "always")
    monkeypatch.setattr("core.privacy.redact.people", lambda store=None: PEOPLE)
    with patch("requests.post") as post:
        res = GroqClient(settings=settings()).generate("Seat Aarav Mehta near the stage")
    post.assert_not_called()
    assert not res["ok"] and "minor" in res["error"]
