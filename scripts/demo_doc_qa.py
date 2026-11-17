"""Mid-term demo stand-in for document Q&A with citations (COP-39 fallback).

Uses the COP-41 ingestion code (core.rag) to index PDFs, retrieves the top chunks for a
question, and asks the local model to answer from them with [1], [2] citations. It stands in
until the `search_documents` tool (COP-6) is in the graph and the chat page shows sources.

    python scripts/demo_doc_qa.py <pdf-or-folder> "your question"

Needs Ollama running with nomic-embed-text and the chat model (OLLAMA_MODEL) pulled.
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

try:
    from core.rag import DocumentIndexer
except ImportError:
    sys.exit("core.rag is missing: this needs COP-41 (document ingestion) merged, or run it on that branch.")
from core.llm_client import OllamaClient

SYSTEM_PROMPT = (
    "Answer only from the numbered sources. Cite them like [1] or [2] after each claim. "
    "If the sources do not contain the answer, say you could not find it in the documents."
)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    path, question = sys.argv[1], sys.argv[2]

    indexer = DocumentIndexer()
    if os.path.isdir(path):
        report = indexer.index_directory(path)
        print(f"Indexed {report['indexed']}, unchanged {report['skipped']}, errors {report['errors']}")
    else:
        report = indexer.index_file(path)
        print(f"{report['filename']}: {report['status']} ({report['chunk_count']} chunks)")

    hits = indexer.store.search(indexer.embedder.embed_text(question), top_k=3)
    if not hits:
        sys.exit("Nothing is indexed yet.")
    context = "\n\n".join(f"[{i}] ({h['filename']}, page {h['page']})\n{h['text']}" for i, h in enumerate(hits, 1))

    result = OllamaClient().generate(f"Sources:\n{context}\n\nQuestion: {question}", SYSTEM_PROMPT)
    print(f"\nQ: {question}\n")
    print(result["text"] if result["ok"] else f"Error: {result['error']}")
    print("\nSources:")
    for i, h in enumerate(hits, 1):
        print(f"  [{i}] {h['filename']}, page {h['page']} (similarity {h['score']:.2f})")
    m = result["metrics"]
    print(f"\n{m['model']} | {m['latency_ms'] / 1000:.2f} s | {m['prompt_tokens']} in / {m['completion_tokens']} out")


if __name__ == "__main__":
    main()
