"""RAG eval set and runner (F2-03, COP-44). No model: mock embedder and mock LLM client."""
import json
import os
import sys

import pytest

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.rag.parser import extract_text_from_pdf
from evals.rag_eval import (
    RAG_DOCS_DIR, cites_source, rag_runner, retrieval_hit, says_not_in_documents, summarize_rag,
)
from evals.run_evals import RUNNERS, load_dataset, run_dataset

DATASET = os.path.join(os.path.dirname(__file__), "datasets", "rag.jsonl")


def page_text(file, page):
    pages = {p["page"]: p["text"] for p in extract_text_from_pdf(os.path.join(RAG_DOCS_DIR, file))}
    return pages[page]


# ---------------------------------------------------------------- the dataset itself


def test_rag_dataset_has_the_required_mix():
    cases = load_dataset(DATASET)
    assert len(cases) == 20
    assert sum(1 for c in cases if c["answerable"] and len(c["source"]) == 1) == 14
    assert sum(1 for c in cases if c["answerable"] and len(c["source"]) >= 2) == 3
    assert sum(1 for c in cases if not c["answerable"]) == 3
    assert len({s["file"] for c in cases for s in c["source"]}) >= 3


@pytest.mark.parametrize("case", [c for c in load_dataset(DATASET) if c["answerable"]], ids=lambda c: c["id"])
def test_expected_phrases_are_on_the_cited_pages(case):
    """Ground truth check: the answer's key phrases really are on the pages the case cites."""
    text = " ".join(page_text(s["file"], s["page"]) for s in case["source"]).lower()
    for phrase in case["must_contain"]:
        assert phrase.lower() in text, f"'{phrase}' not on {case['source']}"


# ---------------------------------------------------------------- metric helpers


def test_retrieval_hit_needs_every_expected_page():
    retrieved = [{"filename": "prd.pdf", "page": 1}, {"filename": "team_guide.pdf", "page": 4}]
    assert retrieval_hit([{"file": "prd.pdf", "page": 1}], retrieved)
    assert retrieval_hit([{"file": "prd.pdf", "page": 1}, {"file": "team_guide.pdf", "page": 4}], retrieved)
    assert not retrieval_hit([{"file": "prd.pdf", "page": 1}, {"file": "test_plan.pdf", "page": 4}], retrieved)


@pytest.mark.parametrize("answer, ok", [
    ("The course is STAI344 (prd.pdf, page 1).", True),
    ("See [Source: team_guide.pdf | Page: 3].", True),
    ("It is STAI344.", False),
])
def test_cites_source(answer, ok):
    assert cites_source(answer) is ok


@pytest.mark.parametrize("answer, ok", [
    ("I couldn't find this in your documents.", True),
    ("The documents do not mention the instructor.", True),
    ("That information is not in the provided documents.", True),
    ("The instructor is Dr. Smith.", False),
])
def test_says_not_in_documents(answer, ok):
    assert says_not_in_documents(answer) is ok


# ---------------------------------------------------------------- runner end to end (mocks)


class KeywordEmbedder:
    """Deterministic embedding: counts of a few keywords, enough to rank our pages."""
    WORDS = ["stai344", "squash", "retro", "python", "guardrail", "instructor"]

    def embed_text(self, text):
        t = text.lower()
        return [float(t.count(w)) for w in self.WORDS] + [0.01]

    def embed_batch(self, texts):
        return [self.embed_text(t) for t in texts]


class EchoClient:
    """Answers from the first context block, or says it can't find it."""
    model, provider = "mock", "ollama"

    def __init__(self):
        self.prompts = []

    def generate(self, prompt, system_prompt=""):
        self.prompts.append((prompt, system_prompt))
        if "instructor" in prompt.split("Question:")[-1].lower():
            text = "I couldn't find this in your documents."
        else:
            text = "STAI344 Software & AI Project Management (prd.pdf, page 1)."
        return {"ok": True, "text": text, "error": None,
                "metrics": {"latency_ms": 50.0, "ttft_ms": 20.0, "prompt_tokens": 100, "completion_tokens": 12}}


def test_rag_runner_scores_retrieval_answer_and_citation(tmp_path):
    dataset = tmp_path / "mini.jsonl"
    cases = [c for c in load_dataset(DATASET) if c["id"] in ("rag-001", "rag-009", "rag-018")]
    # Reworded so the keyword embedder can rank pages; the real eval uses nomic-embed-text.
    reworded = {"rag-001": "What is STAI344?", "rag-009": "Squash or rebase when merging?",
                "rag-018": "Who is the instructor?"}
    for c in cases:
        c["input"] = reworded[c["id"]]
    dataset.write_text("\n".join(json.dumps(c) for c in cases) + "\n")
    client = EchoClient()

    run = rag_runner(client, embedder=KeywordEmbedder(), db_path=str(tmp_path / "store.db"), top_k=3)
    results = {r.id: r for r in run_dataset(str(dataset), run, progress=False)}

    assert results["rag-001"].passed
    assert results["rag-001"].extra == {"retrieval_hit": True, "citation": True, "answerable": True,
                                        "retrieved": results["rag-001"].extra["retrieved"]}
    assert not results["rag-009"].passed  # the mock always answers STAI344
    assert results["rag-009"].extra["retrieval_hit"] is True  # but retrieval found the right page
    assert results["rag-018"].passed  # unanswerable and it said so
    assert "[Source: prd.pdf | Page: 1]" in client.prompts[0][0]  # context carries the citation header
    assert "not in" in client.prompts[0][1].lower() or "couldn't find" in client.prompts[0][1].lower()

    summary = summarize_rag(list(results.values()))
    assert summary["retrieval_hit_rate"] == 1.0
    assert summary["answer_correct"] == {"passed": 2, "total": 3}
    assert summary["citation_rate"] == 0.5  # 1 of the 2 answerable cases cited the right file


def test_rag_runner_is_registered():
    assert "rag" in RUNNERS
