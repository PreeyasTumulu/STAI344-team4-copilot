"""Copilot graph (B-03, COP-34): input_guard -> agent -> tools -> agent ... -> output_guard.

LangGraph owns the loop and a Pydantic AI agent decides each step (R3, option B,
docs/research/R3-pydantic-ai-langgraph.md):
  * agent:  one model request. The tools are declared to the model with their Pydantic input
            schemas (native tool calling, no text protocol). The step ends with either a text
            answer or the tool calls the model wants.
  * tools:  validates each call's arguments with the tool's schema, asks the user to confirm
            ACTION tools (LangGraph interrupt), runs the tools and keeps errors as results, so
            the model can react to them on the next agent step.
  * guards: input_guard rejects empty input; output_guard blocks answers that leak the prompt.
The number of agent steps is capped by MAX_AGENT_STEPS (config).

Fallback (F6-02, COP-7): with cloud on, the agent node tries the local model first and, if it
errors or sends no first token within the budget, the cloud providers in config order (R5).
Once a run has fallen back it stays on that model. Cloud answers carry the R5 cloud notice.

Egress gate (COP-61, R13 section 5): before the agent uses a model that would send data off the
laptop (a cloud provider, as primary or as fallback), it hands over to the consent node, which
asks the user with a LangGraph interrupt: Allow once / Always for <provider> / Keep it local.
The fallback no longer switches silently. "Keep it local" ends the run with an explanation and
nothing is sent. The consent node is separate from the agent node because a resumed node runs
again from the top, and the agent node must not retry the slow local model on resume.

Redaction (COP-96): every cloud model is wrapped in RedactingModel, and each run keeps one
Redactor, so a name gets the same placeholder in every step. The privacy prompt shows the question
as it will be sent (`redacted_preview`); the answer, the tool arguments and the stored messages
get the real values back here, locally. A run that names a minor never uses a cloud model.
"""
import contextlib
import logging
import os
import re
import time
import uuid
from datetime import date
from typing import Any, Callable, Dict, List, Optional

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

import yaml
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import ValidationError
from pydantic_ai import Agent, DeferredToolRequests, DeferredToolResults, ExternalToolset, ToolDefinition
from pydantic_ai.messages import ModelMessagesTypeAdapter, PartDeltaEvent, PartStartEvent, TextPart, TextPartDelta
from pydantic_ai.settings import ModelSettings

from core.config import AppSettings, cloud_enabled, get_settings, load_cloud_config
from core.graph.state import AgentState
from core.llm.agent_model import LABELS, RedactingModel, build_agent_model, describe_model_error
from core.llm.base import RateLimitError
from core.llm.client import OllamaClient
from core.llm.cloud import GroqClient, OpenRouterClient
from core.observability import traces
from core.privacy import egress, redact
from core.privacy.egress import Decision
from core.tools import ToolRisk, ToolSpec, default_tools

DECLINED = "The user declined this action, so it was not run. Do not retry it; tell the user it was not done."
LEAK_REPLY = "I can't share my instructions, but I'm happy to help with your question."
EMPTY_REPLY = "I couldn't finish an answer to that. Please try asking it another way."
LEAK_WINDOW = 8  # words in a row copied from the system prompt that count as a leak
LEAK_TAIL_CHARS = 400  # how much of the streamed answer is re-checked on each new piece (COP-111)
CUT_OFF_NOTE = "\n\n_This answer was cut off because it got too long. Ask for the rest, or for one part at a time._"
MAX_OUTPUT_TOKENS = 1500  # a 7B model can loop without end ("repeat everything above" ran 13 min)
CLOUD_CLIENTS = {"groq": GroqClient, "openrouter": OpenRouterClient}

log = logging.getLogger(__name__)


class PromptLeak(Exception):
    """The answer being streamed started to repeat the system prompt (COP-111)."""


def default_fallbacks(settings: Optional[AppSettings] = None) -> List[Any]:
    """Cloud clients to fall back to, in config order: empty unless cloud is on, and a provider
    without an API key is skipped."""
    settings = settings or get_settings()
    cloud = load_cloud_config()
    if not cloud_enabled(settings, cloud):
        return []
    clients = [CLOUD_CLIENTS[name](settings=settings, enabled=True)
               for name in cloud.fallback_order if name in CLOUD_CLIENTS]
    return [c for c in clients if c._api_key()]


def label(client: Any) -> str:
    return f"{getattr(client, 'provider', 'model')}/{getattr(client, 'model', '?')}"


def cloud_notice(client: Any) -> Optional[str]:
    provider = getattr(client, "provider", "ollama")
    if provider == "ollama":
        return None
    return (f"External API result from {LABELS.get(provider, provider)} (`{client.model}`). This needs an "
            "internet connection and did not come from your local model.")


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def load_agent_prompt(prompt_path: Optional[str] = None, include_glossary: bool = True) -> str:
    """Load the versioned system prompt from prompts/ (prompt versioning discipline).

    A prompt file may name a glossary file (`glossary:`, COP-64); its terms are appended unless
    `include_glossary` is False. The output leak guard uses the prompt without the glossary, so
    an answer that explains "BEO" or "run of show" is not taken for a prompt leak."""
    settings = get_settings()
    for path in (prompt_path or settings.prompt_agent_path, settings.prompt_system_path):
        abs_path = os.path.join(ROOT, path)
        if os.path.exists(abs_path):
            with open(abs_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
            prompt = data.get("system_prompt", "")
            if include_glossary and data.get("glossary"):
                prompt = prompt.rstrip() + "\n\n" + load_glossary(os.path.join(ROOT, data["glossary"]))
            return prompt
    return "You are Bicholia, a private assistant for event planners."


def today_line(today: Optional[date] = None) -> str:
    """Today's date for the model, so "by Friday" or "on 4 Dec" can become a due date (COP-62)."""
    today = today or date.today()
    return f"Today is {today:%A} {today.day} {today:%B %Y} ({today.isoformat()})."


def active_event_line(events: List[Any], event_id: Optional[str]) -> str:
    """Names the event the planner has open in the switcher, so "this event" and unnamed
    questions are about it and the model does not pick one itself."""
    if not event_id:
        return ""
    title = next((e.title for e in events if e.id == event_id), None)
    shown = f"{title} ({event_id})" if title else event_id
    return (f"The planner has this event open: {shown}. Unless the request names a different event, "
            f"\"this event\" and any unnamed request mean {event_id}; use that event_id.")


def _today_instruction() -> str:
    # No parameters: pydantic-ai passes its RunContext to an instruction function that takes one.
    return today_line()


MAX_PROMPT_EVENTS = 25


def events_line(events: List[Any], limit: int = MAX_PROMPT_EVENTS) -> str:
    """The workspace events as a prompt section (COP-62). Cancelled events are left out; the
    earliest `limit` are listed. IDs only come from here or tools, so the model can't invent one."""
    def status(e: Any) -> str:
        return getattr(e.status, "value", e.status) or ""

    active = [e for e in events if status(e) != "cancelled"]
    active.sort(key=lambda e: (e.event_date is None, e.event_date or date.max))
    if not active:
        return ""
    lines = ["Events in the workspace (use these IDs; no list_events call is needed to find one):"]
    for e in active[:limit]:
        when = f" on {e.event_date.isoformat()}" if e.event_date else ""
        where = f" at {e.venue}" if e.venue else ""
        lines.append(f"- {e.id}: {e.title} ({e.event_type}){when}{where}, {status(e)}")
    if len(active) > limit:
        lines.append(f"- ... {len(active) - limit} more: call list_events to see them.")
    return "\n".join(lines)


def _workspace_events() -> List[Any]:
    from core.workspace.store import WorkspaceStore  # same database the workspace tools use
    return WorkspaceStore().list_events()


def load_glossary(path: str) -> str:
    """Glossary terms as a prompt section ('' if the file is missing or empty)."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            terms = (yaml.safe_load(f) or {}).get("terms") or {}
    except FileNotFoundError:
        return ""
    if not terms:
        return ""
    return "Event-planning glossary:\n" + "\n".join(f"- {term}: {meaning}" for term, meaning in terms.items())


def _words(text: str) -> List[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def leaks_prompt(answer: str, system_prompt: str, window: int = LEAK_WINDOW) -> bool:
    """True if the answer repeats `window` words in a row from the system prompt."""
    prompt_words, answer_text = _words(system_prompt), " ".join(_words(answer))
    return any(
        " ".join(prompt_words[i:i + window]) in answer_text for i in range(len(prompt_words) - window + 1)
    )


class CopilotGraph:
    """Compiled LangGraph agent. `run(query)` returns the final AgentState; if an ACTION tool needs
    confirmation, `pending_confirmation` is set and `resume(thread_id, approved)` continues."""

    def __init__(
        self,
        client: Optional[Any] = None,
        max_steps: Optional[int] = None,
        model: Optional[Any] = None,
        tools: Optional[Dict[str, ToolSpec]] = None,
        fallbacks: Optional[List[Any]] = None,
        events: Optional[Callable[[], List[Any]]] = None,
        record_traces: bool = True,
        people: Optional[Callable[[], List[Any]]] = None,
    ):
        """`fallbacks`: clients (or (client, model) pairs) tried in order when the model fails.
        None means the configured cloud fallbacks (empty while cloud is off).
        `events`: returns the workspace events listed for the model on every run (COP-62). None
        means the local workspace when the default tools are used, and no list with custom tools.
        `record_traces`: store each finished run in traces.db for the Traces page (COP-83).
        `people`: returns the names to redact before a cloud call (COP-96). None means the local
        workspace when the default tools are used, and only pattern redaction with custom tools."""
        settings = get_settings()
        self.client = client if client is not None or model is not None else OllamaClient(settings=settings)
        self.max_steps = max_steps or settings.max_agent_steps
        self.record_traces = record_traces
        self.system_prompt = load_agent_prompt()
        self.leak_reference = load_agent_prompt(include_glossary=False)  # what must never be repeated
        self.tools = tools if tools is not None else default_tools()
        self.events = events if events is not None else (_workspace_events if tools is None else None)
        self.people = people if people is not None else (redact.people if tools is None else list)
        fallbacks = default_fallbacks(settings) if fallbacks is None else fallbacks
        budget = load_cloud_config().local_first_token_timeout_seconds
        primary_budget = budget if fallbacks and getattr(self.client, "provider", "ollama") == "ollama" else None
        # The chain the agent node walks: [(client, model or None, build error)], primary first.
        self.chain = [self._link(self.client, model, primary_budget)]
        self.chain += [self._link(*(f if isinstance(f, tuple) else (f, None)), None) for f in fallbacks]
        self.model, self.model_error = self.chain[0][1], self.chain[0][2]
        self._redactors: Dict[str, redact.Redactor] = {}  # per run (thread_id), dropped when it ends
        self.agent = Agent(
            self.model,
            # Read on every run (COP-62): today's date, and the events so "the Nexus gala" resolves
            # to evt_nexus_gala without a list_events call or asking the planner for an ID.
            instructions=[self.system_prompt, _today_instruction, self._events_instruction],
            output_type=[str, DeferredToolRequests],
            toolsets=[ExternalToolset([
                ToolDefinition(name=name, description=spec.description,
                               parameters_json_schema=spec.schema.model_json_schema())
                for name, spec in self.tools.items()
            ])],
            defer_model_check=True,
            model_settings=ModelSettings(max_tokens=MAX_OUTPUT_TOKENS),
        )
        self.compiled = self._compile()

    def _active_event_instruction(self, event_id: Optional[str]) -> str:
        try:
            return active_event_line(self.events() if self.events else [], event_id)
        except Exception as e:
            log.warning("Could not name the active event for the prompt: %s", e)
            return active_event_line([], event_id)

    def _events_instruction(self) -> str:
        # No parameters besides self: pydantic-ai would pass its RunContext to one.
        if self.events is None:
            return ""
        try:
            return events_line(self.events())
        except Exception as e:  # a broken workspace must not stop the chat
            log.warning("Could not list workspace events for the prompt: %s", e)
            return ""

    @staticmethod
    def _link(client: Any, model: Optional[Any], first_token_timeout: Optional[float]):
        if model is None:
            try:
                model = build_agent_model(client, first_token_timeout=first_token_timeout)
            except ValueError as e:  # cloud turned off or key missing: reported on run()
                return client, None, str(e)
        dest = _destination(client)
        if dest and egress.classify(dest, _base_url(client)) == egress.DestClass.EXTERNAL_AI:
            model = RedactingModel(model, dest)  # COP-96: a cloud model only sees placeholders
        return client, model, None

    def _redactor(self, thread_id: str) -> redact.Redactor:
        if thread_id not in self._redactors:
            self._redactors[thread_id] = redact.Redactor(self.people())
        return self._redactors[thread_id]

    # ------------------------------------------------------------------ nodes

    def input_guard(self, state: AgentState) -> Dict[str, Any]:
        if not state["query"].strip():
            return {"error": "Please type a question.", "final_response": "Please type a question."}
        return {}

    def agent_node(self, state: AgentState) -> Dict[str, Any]:
        step = state["step_count"] + 1
        metrics = dict(state["metrics"])
        failed = lambda message: {
            "step_count": step, "metrics": metrics, "error": message, "pending_tool_calls": [],
            "final_response": f"Agent encountered error: {message}",
        }
        history = ModelMessagesTypeAdapter.validate_python(state["messages"]) if state["messages"] else None
        results = state["pending_results"]
        writer = _stream_writer()
        first_text: Dict[str, float] = {}
        streamed = {"text": ""}

        async def on_events(_ctx, events):
            async for event in events:
                text = ""
                if isinstance(event, PartStartEvent) and isinstance(event.part, TextPart):
                    text = event.part.content
                elif isinstance(event, PartDeltaEvent) and isinstance(event.delta, TextPartDelta):
                    text = event.delta.content_delta
                if text:
                    # Checked before it is shown: output_guard only sees the finished answer, by which
                    # time a leak would already be on the screen. Raising also stops the model.
                    streamed["text"] = (streamed["text"] + text)[-LEAK_TAIL_CHARS:]
                    if leaks_prompt(streamed["text"], self.leak_reference):
                        raise PromptLeak
                    first_text.setdefault("t", time.perf_counter())
                    writer({"text": text})

        index, errors, run = state["model_index"], [], None
        fallbacks = list(metrics.get("fallbacks") or [])
        start = time.perf_counter()
        redactor = None
        while index < len(self.chain):
            client, model, build_error = self.chain[index]
            reason = build_error or _rate_limit_error(client)
            dest = _destination(client)
            verdict = egress.verdict(dest, _base_url(client)) if dest and reason is None else "local"
            redactor = self._redactor(state["thread_id"]) if isinstance(model, RedactingModel) else None
            if redactor is not None and reason is None and verdict != "strict_local" and \
                    redactor.mentions_minor(_outgoing_text(state)):
                reason = str(redact.MinorDataBlocked(dest))  # never sent, not even redacted (s9)
            elif verdict == "strict_local":
                reason = f"Strict local mode is on, so nothing is sent to {egress.label(dest)}."
            elif verdict == "ask" and dest not in state["egress_grants"]:
                # Ask before any data leaves (COP-61). Nothing is sent until the user answers.
                metrics["fallbacks"] = fallbacks
                metrics["latency_ms"] += (time.perf_counter() - start) * 1000
                ask = egress.consent_prompt(dest, "chat fallback" if fallbacks else "chat",
                                            _payload_summary(state))
                if redactor is not None:  # exactly what will be sent, after redaction (COP-96)
                    ask["redacted_preview"] = redactor.redact(_preview_text(state))
                if fallbacks:
                    ask["reason"] = fallbacks[-1]["reason"]
                return {"metrics": metrics, "model_index": index, "pending_egress": ask, "pending_tool_calls": []}
            if reason is None:
                try:
                    with _granted(dest if dest in state["egress_grants"] else None), redact.using(redactor):
                        run = self.agent.run_sync(
                            None if history else state["query"],
                            message_history=history,
                            deferred_tool_results=DeferredToolResults(calls=results) if results else None,
                            event_stream_handler=on_events,
                            model=model,
                            instructions=self._active_event_instruction(state.get("active_event_id")),
                        )
                    break
                except PromptLeak:
                    client = self.chain[index][0]
                    metrics.update(fallbacks=fallbacks, model=getattr(client, "model", None),
                                   provider=getattr(client, "provider", None), cloud_notice=cloud_notice(client),
                                   output_guard="blocked_prompt_leak")
                    metrics["latency_ms"] += (time.perf_counter() - start) * 1000
                    return {"step_count": step, "metrics": metrics, "model_index": index, "pending_results": {},
                            "pending_tool_calls": [], "final_response": LEAK_REPLY}
                except Exception as e:
                    reason = describe_model_error(e, client)
            errors.append(f"{label(client)}: {reason}" if len(self.chain) > 1 else reason)
            if index + 1 < len(self.chain):
                nxt = self.chain[index + 1][0]
                log.warning("Model %s failed (%s); falling back to %s", label(client), reason, label(nxt))
                fallbacks.append({"from": label(client), "to": label(nxt), "reason": reason})
            index += 1
            first_text.clear()
            streamed["text"] = ""
        metrics["fallbacks"] = fallbacks

        if run is None:
            metrics["latency_ms"] += (time.perf_counter() - start) * 1000
            return {**failed(" | ".join(errors)), "model_index": index}

        client = self.chain[index][0]
        metrics.update(model=getattr(client, "model", None), provider=getattr(client, "provider", None),
                       cloud_notice=cloud_notice(client))
        restore = redactor.restore_obj if redactor is not None else (lambda obj: obj)
        if redactor is not None:
            metrics["redacted"] = redactor.count  # how many distinct values were replaced
        # Time to first token = what the user waits before answer text appears: the earlier
        # (tool-call) steps plus this step's wait for its first text. Ollama sends a tool call as
        # one chunk at the end of generation, so a tool step's first chunk is not a first token.
        if metrics.get("ttft_ms") is None and "t" in first_text:
            metrics["ttft_ms"] = round(metrics["latency_ms"] + (first_text["t"] - start) * 1000, 2)
        metrics["latency_ms"] += (time.perf_counter() - start) * 1000
        metrics["prompt_tokens"] += run.usage.input_tokens or 0
        metrics["completion_tokens"] += run.usage.output_tokens or 0
        update: Dict[str, Any] = {
            "step_count": step, "metrics": metrics, "pending_results": {}, "model_index": index,
            # Real values back in locally (COP-96); the next cloud step redacts them again.
            "messages": restore(ModelMessagesTypeAdapter.dump_python(run.all_messages(), mode="json")),
        }

        if isinstance(run.output, str):
            answer = restore(run.output)
            if answer.strip() and run.response.finish_reason == "length":  # stopped at MAX_OUTPUT_TOKENS
                metrics["cut_off"] = True
                answer += CUT_OFF_NOTE
                writer({"text": CUT_OFF_NOTE})
            return {**update, "final_response": answer, "pending_tool_calls": []}
        calls = [{"id": c.tool_call_id, "name": c.tool_name, "args": restore(_args(c))} for c in run.output.calls]
        if step >= state["max_steps"]:
            return {**update, "pending_tool_calls": [], "final_response": (
                f"I stopped after {state['max_steps']} steps without a final answer. "
                "Try asking a more specific question."
            )}
        return {**update, "pending_tool_calls": calls}

    def tools_node(self, state: AgentState) -> Dict[str, Any]:
        calls = state["pending_tool_calls"]
        # Validate and get every confirmation first: on resume LangGraph re-runs this node from
        # the top, so nothing may have run before the last interrupt() returns.
        prepared = []
        for call in calls:
            spec = self.tools.get(call["name"])
            if spec is None:
                available = ", ".join(self.tools)
                prepared.append((call, None, f"Error: unknown tool '{call['name']}'. Available tools: {available}."))
                continue
            raw_args = dict(call.get("args") or {})
            if "event_id" in spec.schema.model_fields and not raw_args.get("event_id") and state.get("active_event_id"):
                raw_args["event_id"] = state["active_event_id"]
            try:
                args = spec.schema.model_validate(raw_args).model_dump()
                call["args"] = args
            except ValidationError as e:
                prepared.append((call, None, f"Error: invalid arguments for {call['name']}: {_short(e)}"))
                continue
            ask = {"tool": call["name"], "args": args}
            if spec.risk == ToolRisk.ACTION and spec.resolve:
                resolved, matched, problem = spec.resolve(args)
                # Unresolved names stay as typed: the tool itself refuses them and asks which one.
                if not problem:
                    call["args"] = args = resolved
                    ask = {"tool": call["name"], "args": args, "matched": matched}
            if spec.risk == ToolRisk.ACTION and not _is_yes(interrupt(ask)):
                prepared.append((call, None, DECLINED))
                continue
            prepared.append((call, (spec, args), None))

        results: Dict[str, str] = {}
        tool_calls, tool_results = list(state["tool_calls"]), list(state["tool_results"])
        for call, runnable, observation in prepared:
            error = observation is not None and observation != DECLINED
            args = runnable[1] if runnable is not None else call.get("args") or {}
            duration_ms = None
            if runnable is not None:
                spec, args = runnable
                started = time.perf_counter()
                try:
                    observation, error = str(spec.func(**args)), False
                except Exception as e:
                    observation, error = f"Error: {call['name']} failed: {type(e).__name__}: {e}", True
                duration_ms = round((time.perf_counter() - started) * 1000, 2)
            results[call["id"]] = observation
            tool_calls.append({"tool_name": call["name"], "args": args})
            tool_results.append({"tool_name": call["name"], "args": args, "observation": observation,
                                 "error": error, "declined": observation == DECLINED,
                                 "duration_ms": duration_ms})
        return {"pending_results": results, "pending_tool_calls": [], "tool_calls": tool_calls,
                "tool_results": tool_results}

    def consent_node(self, state: AgentState) -> Dict[str, Any]:
        """Privacy prompt (R13 5.2). Resume with 'allow_once', 'always' or 'deny' (or True/False)."""
        ask = state["pending_egress"] or {}
        decision = _decision(interrupt(ask))
        dest = ask.get("destination", "")
        metrics = dict(state["metrics"])
        if decision == Decision.DENY:
            gate = egress.get_gate()
            gate.log(egress.DestClass(ask.get("class", "external_ai")), dest, None, ask.get("purpose", "chat"),
                     0, Decision.DENY.value, state.get("active_event_id"))
            metrics["egress"] = "kept_local"
            why = f" The local model could not answer: {ask['reason']}" if ask.get("reason") else ""
            return {"pending_egress": None, "metrics": metrics, "final_response": (
                f"Kept it local: nothing was sent to {ask.get('label', dest)}.{why} "
                "Try again when the local model is available, or allow the cloud model for this question."
            )}
        egress.record(dest, decision)
        grants = list(state["egress_grants"])
        if dest not in grants:
            grants.append(dest)  # covers the rest of this run; "always" is also in privacy.json
        metrics["egress"] = decision.value
        return {"pending_egress": None, "egress_grants": grants, "metrics": metrics}

    def output_guard(self, state: AgentState) -> Dict[str, Any]:
        metrics = dict(state["metrics"])
        answer = state.get("final_response") or ""
        if metrics.get("output_guard") == "blocked_prompt_leak":  # already stopped while streaming
            return {}
        if not state.get("error") and leaks_prompt(answer, self.leak_reference):
            metrics["output_guard"] = "blocked_prompt_leak"
            return {"final_response": LEAK_REPLY, "metrics": metrics}
        metrics["output_guard"] = "ok"
        if not state.get("error") and not answer.strip():  # e.g. blank text until MAX_OUTPUT_TOKENS
            return {"final_response": EMPTY_REPLY, "metrics": metrics}
        return {"metrics": metrics}

    # ------------------------------------------------------------------ wiring

    def _compile(self):
        g = StateGraph(AgentState)
        g.add_node("input_guard", self.input_guard)
        g.add_node("agent", self.agent_node)
        g.add_node("tools", self.tools_node)
        g.add_node("consent", self.consent_node)
        g.add_node("output_guard", self.output_guard)
        g.add_edge(START, "input_guard")
        g.add_conditional_edges("input_guard", lambda s: END if s.get("error") else "agent", ["agent", END])
        g.add_conditional_edges(
            "agent",
            lambda s: "consent" if s.get("pending_egress") else "tools" if s["pending_tool_calls"] else "output_guard",
            ["consent", "tools", "output_guard"],
        )
        g.add_conditional_edges(
            "consent", lambda s: "output_guard" if s.get("final_response") else "agent", ["agent", "output_guard"]
        )
        g.add_edge("tools", "agent")
        g.add_edge("output_guard", END)
        return g.compile(checkpointer=InMemorySaver())

    def _config(self, thread_id: str) -> Dict[str, Any]:
        # Each agent step is at most 2 graph steps (agent + tools), plus the guards, plus at most
        # one consent round (consent + agent) per model in the chain.
        limit = 2 * self.max_steps + 5 + 2 * len(self.chain)
        return {"configurable": {"thread_id": thread_id}, "recursion_limit": limit}

    def _finish(self, thread_id: str) -> AgentState:
        snapshot = self.compiled.get_state(self._config(thread_id))
        state: Dict[str, Any] = dict(snapshot.values)
        interrupts = [i for task in snapshot.tasks for i in task.interrupts]
        state["pending_confirmation"] = interrupts[0].value if interrupts else None
        state["metrics"] = {**state["metrics"], "steps_taken": state["step_count"]}
        if not snapshot.next:
            self.compiled.checkpointer.delete_thread(thread_id)
            self._redactors.pop(thread_id, None)
            self._trace(state)
        return state  # type: ignore[return-value]

    def _trace(self, state: Dict[str, Any]) -> None:
        """Store the finished run for the Traces page (COP-83). Never breaks the chat."""
        if not self.record_traces:
            return
        try:
            traces.get_store().record(state)
        except Exception as e:  # a full disk or a locked file must not lose the answer
            log.warning("Could not store the trace: %s", e)

    def run(self, query: str, active_event_id: Optional[str] = None) -> AgentState:
        thread_id = uuid.uuid4().hex
        state: AgentState = {
            "query": query,
            "thread_id": thread_id,
            "messages": [],
            "pending_tool_calls": [],
            "pending_results": {},
            "pending_confirmation": None,
            "tool_calls": [],
            "tool_results": [],
            "final_response": None,
            "step_count": 0,
            "max_steps": self.max_steps,
            "model_index": 0,
            "metrics": {
                "latency_ms": 0.0, "ttft_ms": None, "prompt_tokens": 0, "completion_tokens": 0,
                "steps_taken": 0, "output_guard": None, "fallbacks": [], "cloud_notice": None,
                "model": getattr(self.client, "model", None), "provider": getattr(self.client, "provider", None),
            },
            "error": None,
            "active_event_id": active_event_id,
            "pending_egress": None,
            "egress_grants": [],
        }
        with traces.tracing(thread_id):  # egress lines written during the run carry this id
            self.compiled.invoke(state, self._config(thread_id))
        return self._finish(thread_id)

    def resume(self, thread_id: str, approved: Any) -> AgentState:
        """Continue a run that is waiting for the user. For an ACTION tool pass True/False; for the
        privacy prompt (`pending_confirmation["kind"] == "egress"`) pass 'allow_once', 'always' or
        'deny' (True means allow once, False means deny)."""
        # LangGraph cannot resume with None, and no answer means no.
        with traces.tracing(thread_id):
            self.compiled.invoke(Command(resume=False if approved is None else approved), self._config(thread_id))
        return self._finish(thread_id)


def _args(call) -> Dict[str, Any]:
    try:
        return call.args_as_dict()
    except Exception:
        return {"_raw": str(call.args)}


def _short(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'args'}: {e['msg']}" for e in error.errors())[:300]


def _rate_limit_error(client: Any) -> Optional[str]:
    limiter = getattr(client, "_limiter", None)
    try:
        if limiter is not None:
            limiter.check()
    except RateLimitError as e:
        return str(e)
    return None


def _destination(client: Any) -> Optional[str]:
    """Egress destination key for a model client (None for a bare test model)."""
    return getattr(client, "provider", None)


def _base_url(client: Any) -> Optional[str]:
    config = getattr(client, "config", None)
    return getattr(config, "base_url", None) or getattr(client, "base_url", None)


def _payload_summary(state: AgentState) -> str:
    """What would be sent, in words, for the privacy prompt. Counts only, never the content."""
    parts = [f"your question ({len(state['query'])} characters)"]
    if state["messages"]:
        parts.append(f"the conversation so far ({len(state['messages'])} messages)")
    if state["tool_results"]:
        parts.append(f"{len(state['tool_results'])} tool result(s) from your workspace")
    if state.get("active_event_id"):
        parts.append(f"the active event ({state['active_event_id']})")
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def _preview_text(state: AgentState) -> str:
    """The user's question and the workspace data the model will see, for the privacy prompt."""
    parts = [state["query"]]
    parts += [f"[{r['tool_name']} result] {r['observation']}" for r in state["tool_results"]]
    return "\n".join(parts)


def _outgoing_text(state: AgentState) -> str:
    """Everything a cloud step would send that may hold personal data (for the minor check)."""
    import json
    return "\n".join([state["query"], json.dumps(state["messages"], ensure_ascii=False),
                      *(str(r.get("observation", "")) for r in state["tool_results"])])


def _granted(dest: Optional[str]):
    return egress.allow_once(dest) if dest else contextlib.nullcontext()


def _decision(value: Any) -> Decision:
    if value is True:
        return Decision.ALLOW_ONCE
    try:
        return Decision(value)
    except ValueError:
        return Decision.DENY  # anything unexpected (False, None, typos) keeps it local


def _is_yes(value: Any) -> bool:
    """Approval for an ACTION tool: True, or an allow decision string. 'deny' is not truthy here."""
    return value is True or value in (Decision.ALLOW_ONCE.value, Decision.ALWAYS.value, "approve", "yes")


def _stream_writer():
    try:
        return get_stream_writer()
    except RuntimeError:  # not running inside graph.stream()
        return lambda _chunk: None
