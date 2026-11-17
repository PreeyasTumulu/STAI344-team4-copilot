"""Pure, Streamlit-free helpers for the Chat page (COP-46).

Kept free of ``streamlit`` on purpose so the logic — error wording, the metrics line, and
source extraction — is unit-testable in CI (evals/test_chat_helpers.py) without a browser.
"""
import json
from typing import Any, Dict, List, Optional, Tuple

# Each rule: (needles, icon, headline, hint). First match wins. Needles are matched
# case-insensitively against the model-layer error string, so the UI never shows a stack
# trace — just a readable headline, a hint, and the provider's own one-line message.
_ERROR_RULES = [
    (("cloud models are off", "cloud_enabled", "set cloud_enabled"),
     "☁️", "Cloud models are off", "Turn them on in Settings — they are off by default."),
    (("not set", "add it to .env", "rejected the api key", "check groq_api_key", "check openrouter_api_key", "http 401", "http 403"),
     "🔑", "Cloud API key problem", "Check the provider key in your `.env` file."),
    (("rate limit", "quota", "http 402", "http 429", "wait a minute"),
     "🚦", "Rate limit or quota reached", "Wait a minute and try again. For cloud models, check your provider quota."),
    (("not found", "not pulled", "ollama pull"),
     "📥", "Model isn't installed", "Pull it with the `ollama pull …` command in the message, then retry."),
    (("timed out", "timeout", "first-token timeout", "stopped responding", "no answer within"),
     "⏱️", "The model timed out", "It may be busy or cold-starting. Try again, or pick a smaller model in Settings."),
    (("failed to connect", "ollama serve", "could not reach", "connection", "offline"),
     "🔌", "Can't reach the model", "Start Ollama with `ollama serve` (or check your connection for cloud), then retry."),
]


def classify_error(message: Optional[str]) -> Tuple[str, str, str]:
    """Map a model-layer error string to (icon, headline, hint). Never raises."""
    text = (message or "").lower()
    for needles, icon, headline, hint in _ERROR_RULES:
        if any(n in text for n in needles):
            return icon, headline, hint
    return "⚠️", "Something went wrong", "Please try again."


def format_metrics_line(metrics: Optional[Dict[str, Any]], model: Optional[str] = None) -> str:
    """One-line footer: model · TTFT · total · tokens. Tolerates missing/None values.
    After a cloud fallback (COP-7) the model also shows its provider and what it fell back from."""
    m = metrics or {}
    name = m.get("model") or model or "model"
    fallbacks = m.get("fallbacks") or []
    suffix = f" ({m.get('provider') or '?'}, fallback from {fallbacks[0]['from']})" if fallbacks else ""
    ttft = m.get("ttft_ms")
    total = m.get("latency_ms") or 0
    tokens_in = m.get("prompt_tokens") or 0
    tokens_out = m.get("completion_tokens") or 0
    ttft_str = f"{ttft:.0f} ms" if ttft else "—"
    return (
        f"`{name}`{suffix} · TTFT {ttft_str} · {total:.0f} ms total · "
        f"{tokens_in} in / {tokens_out} out"
    )


def _as_list(observation: Any) -> List[Any]:
    """A tool observation may be a list, a JSON string, or a dict — normalise to a list."""
    if isinstance(observation, list):
        return observation
    if isinstance(observation, dict):
        return [observation]
    if isinstance(observation, str):
        try:
            parsed = json.loads(observation)
        except (json.JSONDecodeError, TypeError):
            return []
        return parsed if isinstance(parsed, list) else [parsed]
    return []


def extract_sources(tool_results: Optional[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Pull (file, page, score) citations from a document-search tool result.

    Looks for results from ``search_documents`` (COP-6) and tolerates the chunk shape the
    SQLite vector store returns (``filename``/``page``/``score``). Returns [] when the agent
    used no search tool, so the caller can show an empty-state note until COP-6 merges.
    """
    sources: List[Dict[str, Any]] = []
    seen = set()
    for result in tool_results or []:
        name = (result.get("tool_name") or "").lower()
        if "search_documents" not in name and "search_knowledge" not in name:
            continue
        for item in _as_list(result.get("observation")):
            if not isinstance(item, dict):
                continue
            file = item.get("filename") or item.get("file") or item.get("source")
            if not file:
                continue
            page = item.get("page")
            key = (file, page)
            if key in seen:
                continue
            seen.add(key)
            sources.append({"file": file, "page": page, "score": item.get("score")})
    return sources


# A stub search_documents result so the sources drawer can be demoed before COP-6 lands.
STUB_SEARCH_RESULT: Dict[str, Any] = {
    "tool_name": "search_documents",
    "observation": [
        {"filename": "ml_week3.pdf", "page": 4, "score": 0.82},
        {"filename": "ml_week3.pdf", "page": 5, "score": 0.74},
        {"filename": "syllabus.pdf", "page": 1, "score": 0.61},
    ],
}
