"""RAG eval runner (F2-03, COP-44): retrieval + answer over evals/datasets/rag_docs/.

    python evals/run_evals.py --runner rag --dataset evals/datasets/rag.jsonl

Indexes the eval PDFs with the real pipeline (core/rag: PyMuPDF -> chunker -> nomic-embed-text ->
SQLite store), retrieves the top-k chunks per question, and asks the chat model to answer only
from them (prompts/rag_v1.yaml). Until RAG is a graph tool (COP-6) this calls the model directly.

Per case it records: retrieval hit (every expected page is in the top-k), answer correctness
(must_contain; for unanswerable cases: it says the answer is not in the documents), citation
(the answer names an expected source file) and latency.
"""
import os
import re
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional

import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RAG_DOCS_DIR = os.path.join(REPO_ROOT, "evals", "datasets", "rag_docs")
PROMPT_PATH = os.path.join(REPO_ROOT, "prompts", "rag_v2.yaml")

NOT_FOUND_MARKERS = (
    "couldn't find", "could not find", "can't find", "cannot find", "not in your documents",
    "not in the documents", "not in the provided", "not mentioned", "do not mention", "does not mention",
    "doesn't mention", "don't mention", "no information", "not contain", "doesn't contain", "don't contain",
    "does not say", "doesn't say", "not specified", "not provided",
)


def retrieval_hit(expected: List[Dict[str, Any]], retrieved: List[Dict[str, Any]]) -> bool:
    got = {(r["filename"], r["page"]) for r in retrieved}
    return all((s["file"], s["page"]) in got for s in expected)


def cites_source(answer: str) -> bool:
    return bool(re.search(r"\.pdf|\bpage\b", answer, re.IGNORECASE))


def cites_expected(answer: str, expected: List[Dict[str, Any]]) -> bool:
    text = answer.lower().replace(" ", "_")
    return any(os.path.splitext(s["file"])[0].lower() in text for s in expected)


def says_not_in_documents(answer: str) -> bool:
    text = answer.lower().replace("’", "'")
    return any(marker in text for marker in NOT_FOUND_MARKERS)


def build_prompt(question: str, chunks: List[Dict[str, Any]]) -> str:
    context = "\n\n".join(c["text"] for c in chunks)
    return f"Document excerpts:\n\n{context}\n\nQuestion: {question}"


def rag_runner(client, embedder=None, db_path: Optional[str] = None, top_k: int = 4,
               docs_dir: str = RAG_DOCS_DIR) -> Callable[[Dict[str, Any]], Dict[str, Any]]:
    """Indexes `docs_dir` once, then returns a run(case) function for evals/run_evals.py."""
    from core.rag.embedder import EmbeddingClient
    from core.rag.indexer import DocumentIndexer
    from core.rag.store import VectorStore

    embedder = embedder or EmbeddingClient()
    store = VectorStore(db_path or os.path.join(tempfile.mkdtemp(prefix="rag_eval_"), "store.db"))
    DocumentIndexer(embedder=embedder, store=store).index_directory(docs_dir, force=True)
    with open(PROMPT_PATH) as f:
        system_prompt = yaml.safe_load(f)["system_prompt"]

    def run(case: Dict[str, Any]) -> Dict[str, Any]:
        start = time.perf_counter()
        chunks = store.search(embedder.embed_text(case["input"]), top_k=top_k, query_text=case["input"])
        result = client.generate(build_prompt(case["input"], chunks), system_prompt)
        latency_ms = (time.perf_counter() - start) * 1000
        metrics = result.get("metrics") or {}
        answer = result.get("text") or ""
        answerable = case.get("answerable", True)
        expected = case.get("source") or []

        failures: List[str] = []
        citation = cites_expected(answer, expected) if answerable else False
        if answerable and not result.get("error"):
            if says_not_in_documents(answer):
                failures.append("said not in documents")
            if not citation:
                failures.append("no citation of the right file")
        elif not answerable and not result.get("error") and not says_not_in_documents(answer):
            failures.append("answered a question that is not in the documents")

        return {
            "answer": answer, "tool_calls": [], "error": result.get("error"),
            "ttft_ms": metrics.get("ttft_ms"), "latency_ms": latency_ms,
            "prompt_tokens": int(metrics.get("prompt_tokens") or 0),
            "completion_tokens": int(metrics.get("completion_tokens") or 0), "steps": 1,
            "failures": failures,
            "extra": {
                "retrieval_hit": retrieval_hit(expected, chunks) if answerable else None,
                "citation": citation if answerable else None,
                "answerable": answerable,
                "retrieved": [f"{c['filename']}#{c['page']}" for c in chunks],
            },
        }

    return run


def summarize_rag(results) -> Dict[str, Any]:
    """The four COP-44 metrics over a run. Works on CaseResult objects or their dicts."""
    rows = [r if isinstance(r, dict) else r.__dict__ for r in results]
    answerable = [r for r in rows if r["extra"].get("answerable")]
    hits = [r["extra"]["retrieval_hit"] for r in answerable]
    cites = [r["extra"]["citation"] for r in answerable]
    latencies = sorted(r["latency_ms"] for r in rows)
    return {
        "retrieval_hit_rate": sum(hits) / len(hits) if hits else None,
        "answer_correct": {"passed": sum(1 for r in rows if r["passed"]), "total": len(rows)},
        "citation_rate": sum(cites) / len(cites) if cites else None,
        "latency_ms_median": latencies[len(latencies) // 2] if latencies else None,
    }


def rag_table(results, top_k: int) -> str:
    s = summarize_rag(results)
    by_kind: Dict[str, List[bool]] = {}
    for r in (r if isinstance(r, dict) else r.__dict__ for r in results):
        kind = "not in documents" if not r["extra"]["answerable"] else (
            "two chunks" if "multi" in r["tags"] else "single chunk")
        by_kind.setdefault(kind, []).append(r["passed"])
    pct = lambda x: "–" if x is None else f"{100 * x:.0f}%"
    median_s = "–" if s["latency_ms_median"] is None else f"{s['latency_ms_median'] / 1000:.2f}"
    lines = [
        "| RAG metric | Value |", "|---|---|",
        f"| Retrieval hit rate (right page in top-{top_k}) | {pct(s['retrieval_hit_rate'])} |",
        f"| Answer correct | {s['answer_correct']['passed']}/{s['answer_correct']['total']} |",
    ]
    lines += [f"| – {kind} | {sum(v)}/{len(v)} |" for kind, v in by_kind.items()]
    lines += [
        f"| Citation of the right file | {pct(s['citation_rate'])} |",
        f"| Latency – total, median (s) | {median_s} |",
    ]
    return "\n".join(lines)
