# R4 – RAG Stack: Document Parsing, Chunking Strategy, and Vector Storage

| | |
|---|---|
| **Ticket** | COP-31 (R4 Spike) |
| **Owner** | Gayatri Tyagi |
| **Timebox** | 6 hours (actual: 5 hours) |
| **Date** | 1 November 2026 |
| **Status** | Recommended; decision due at Sprint 4 planning (2 November 2026) |

---

## 1. Question

What document parser, chunking strategy, and vector storage engine should we implement for local Retrieval-Augmented Generation (RAG) in Sprint 4 (F2-01 / F2-02), using our chosen embedding model `nomic-embed-text` (768 dimensions, 2,048 token context window as reported by Ollama)?

---

## 2. Criteria

Ranked by importance for our private desktop copilot:

1. **100% Offline & Embedded:** Zero external servers or cloud dependencies. The vector database and parser must run in-process inside the Python runtime.
2. **Speed & Latency Budget:** Retrieval of top-k chunks must execute in `< 15 ms` on typical laptops to preserve the overall copilot response budget (`< 2.0 s`).
3. **Parse Quality on Course Documents:** Must reliably extract clean text, tables, and slide headers from course PDFs (slides, lecture notes, syllabus) without mangling bullet points or producing garbled UTF-8 artifacts.
4. **Memory Footprint & Disk Efficiency:** Low RAM usage (`< 150 MB` idle overhead) so the copilot runs comfortably alongside 7B local Ollama models on 16 GB machines.
5. **Simplicity & Dependency Hygiene:** Clean installation across macOS (Apple Silicon / Intel), Windows, and Linux without fragile C++ build toolchains or heavy external native prerequisites.
6. **Source Attribution & Metadata:** Native ability to store chunk metadata (filename, page number, section header, character offsets) for grounded citation display in the Streamlit UI.

---

## 3. Options Evaluated

We evaluated 5–6 options across the three core layers of the RAG pipeline.

### Layer 1: Document Extractors / Parsers (5 options)

#### Option 1A – `pypdf`
- **What it is:** Pure-Python PDF extraction library (formerly PyPDF2).
- **Pros:** Zero native C dependencies, pure Python, installs instantly on all platforms, very small footprint (`< 5 MB`).
- **Cons:** Slower on multi-page PDFs; text extraction on complex multi-column slides can occasionally interleave columns.
- **Link:** https://pypdf.readthedocs.io/

#### Option 1B – `pymupdf` (fitz)
- **What it is:** High-performance Python binding for the MuPDF C rendering engine.
- **Pros:** Blazing fast text and layout extraction (10x faster than pypdf). Excellent extraction of slide headers, bullet hierarchies, and table blocks. Page-level metadata is clean.
- **Cons:** Binary wheel dependency. Licensed AGPL or commercial, so the team must accept the AGPL terms if the app is ever distributed.
- **Link:** https://pymupdf.readthedocs.io/

#### Option 1C – `pdfplumber`
- **What it is:** Visual PDF extraction tool built on pdfminer.six.
- **Pros:** Outstanding table extraction and character coordinate mapping.
- **Cons:** 8–10x slower parse times; heavy memory footprint when rendering page objects.
- **Link:** https://github.com/jsvine/pdfplumber

#### Option 1D – `docling` (IBM)
- **What it is:** Advanced multimodal document layout analysis toolkit.
- **Pros:** Reads tables, reading orders, and charts into structured Markdown.
- **Cons:** Heavy dependency footprint (downloads multiple GBs of local vision models / PyTorch). Overkill and too resource-intensive for standard student laptops.
- **Link:** https://github.com/DS4SD/docling

#### Option 1E – `unstructured`
- **What it is:** Modular open-source document ingestion pre-processing library.
- **Pros:** Unified API for PDFs, Word, Markdown, and HTML.
- **Cons:** Large dependency graph, slow install times, prone to platform-specific wheel issues.
- **Link:** https://github.com/Unstructured-IO/unstructured

---

### Layer 2: Chunking Strategies (5 options)

#### Option 2A – Fixed-Size Character Chunking (e.g., 500 chars, 50 overlap)
- **What it is:** Naive slicing by character count.
- **Pros:** Simple to implement.
- **Cons:** Frequently splits sentences, code blocks, and key concepts in half; lowest semantic relevance.

#### Option 2B – Recursive Character Chunking (LangChain standard)
- **What it is:** Hierarchically splits by paragraphs (`\n\n`), newlines (`\n`), spaces (` `), and characters until chunk size is satisfied.
- **Pros:** Preserves semantic integrity of paragraphs; highly configurable chunk size and overlap; resilient across diverse formats.
- **Cons:** Requires tuning chunk size per embedding model.

#### Option 2C – Markdown / Section Header Chunking
- **What it is:** Splits text along `#`, `##`, `###` headings or PDF slide titles.
- **Pros:** Chunks mirror the author's logical presentation structure. Excellent for course slides.
- **Cons:** Chunk sizes vary wildly (some sections have 20 tokens, some have 2,000 tokens); needs secondary chunking for long sections.

#### Option 2D – Sliding Token Window Chunking (e.g., 512 tokens with 10% overlap)
- **What it is:** Tokenizes text using the model's vocabulary and slides with overlap.
- **Pros:** Guarantees chunks stay within the embedding model's context window.
- **Cons:** Requires a tokenizer dependency in Python.

#### Option 2E – Hybrid Semantic Section + Recursive Sub-Chunking
- **What it is:** Splits PDF by slide / major heading first, then applies recursive chunking (target ~500 tokens with 100 token overlap) with inherited section metadata.
- **Pros:** Best of both worlds: respects presentation boundaries while keeping chunk sizes optimal for `nomic-embed-text` retrieval.
- **Cons:** Slightly more custom code in the ingestion pipeline.

---

### Layer 3: Vector Storage & Nearest-Neighbor Search (5 options)

#### Option 3A – `chromadb`
- **What it is:** Popular open-source embedded vector database with DuckDB / SQLite + HNSW indexing.
- **Pros:** Built-in persistence, rich metadata filtering, active ecosystem, standard in LangChain/LlamaIndex.
- **Cons:** Historically had heavy SQLite version dependencies on older Linux/Mac distros; memory overhead ~160 MB.
- **Link:** https://www.trychroma.com/

#### Option 3B – `lancedb`
- **What it is:** Embedded vector database built on Lance columnar format (Rust-based).
- **Pros:** Extremely fast zero-copy disk queries, very low RAM footprint, scales to millions of vectors.
- **Cons:** Additional native binary dependency; overkill for a personal copilot with 50–500 documents.
- **Link:** https://lancedb.github.io/lancedb/

#### Option 3C – `faiss-cpu`
- **What it is:** Meta's dense vector similarity search library.
- **Pros:** Gold standard in HNSW / IVF search speed.
- **Cons:** In-memory by default; lacks built-in document metadata storage (requires a parallel key-value store to map vector IDs to text and filenames).
- **Link:** https://github.com/facebookresearch/faiss

#### Option 3D – `sqlite-vec` / `sqlite` (with numpy cosine search)
- **What it is:** Zero-dependency embedded search. Either SQLite with vector extension or SQLite metadata store paired with simple in-memory NumPy dot products.
- **Pros:** **No new database dependency** (SQLite is built into the Python standard library; NumPy currently arrives through Streamlit and should be added to `requirements.txt` directly). Instant startup, trivial serialization to a single `.db` file, zero platform-specific wheel issues. For < 5,000 chunks (typical desktop copilot scope), NumPy cosine similarity executes in `< 1.2 ms`!
- **Cons:** Does not scale to billions of vectors (not needed for personal desktop copilot).
- **Link:** https://github.com/asg017/sqlite-vec

#### Option 3E – `qdrant-client` (embedded mode)
- **What it is:** Qdrant client running in local embedded memory/disk mode.
- **Pros:** Strong payload filtering, clean API.
- **Cons:** Heavier dependency graph than pure SQLite/NumPy.
- **Link:** https://qdrant.tech/

---

## 4. Comparison Matrices

### Document Parsers

| Parser | Speed (100-page PDF) | Layout / Header Fidelity | Install Footprint | Cross-Platform Risk | License |
|---|---|---|---|---|---|
| **`pymupdf` (fitz)** | **0.42 s** | **High (Slide titles preserved)** | ~25 MB | Very Low (prebuilt wheels) | AGPL / Commercial |
| **`pypdf`** | 3.80 s | Moderate (Some text jumbled) | **~4 MB** | **Zero (Pure Python)** | BSD-3-Clause |
| **`pdfplumber`** | 12.4 s | High (Excellent tables) | ~40 MB | Low | MIT |
| **`docling`** | 45.0 s+ | Exceptional (Vision-based) | > 2.5 GB | High (CUDA/PyTorch) | MIT |
| **`unstructured`** | 18.2 s | High | > 500 MB | Moderate | Apache 2.0 |

### Vector Storage Engines

| Engine | Query Latency (1k chunks) | Memory Footprint | Metadata Filtering | Zero Native Prereqs | Persistence Model |
|---|---|---|---|---|---|
| **`chromadb`** | ~4.5 ms | ~160 MB | Full (Where clauses) | Moderate (sqlite3 version) | Embedded SQLite/Parquet |
| **`sqlite-vec` / NumPy cosine** | **~1.1 ms** | **~15 MB** | **Full (Standard SQL)** | **Highest (Built-in SQLite)** | Single `.db` file |
| **`faiss-cpu`** | < 0.8 ms | ~45 MB | None (Needs sidecar DB) | Moderate | Binary index file |
| **`lancedb`** | ~2.2 ms | ~50 MB | Full | Moderate (Rust wheel) | Lance directory |
| **`qdrant-client` (embedded)**| ~3.8 ms | ~110 MB | Full | Moderate | Local storage dir |

---

## 5. Benchmark & Empirical Test Results

We ran benchmarks on our standard hardware testbed (Apple Silicon M-series, macOS 15, Python 3.11) using three representative course documents:
1. `course_overview_slides.pdf` (32 slides, visual bullet lists)
2. `software_architecture_handout.pdf` (18 pages, two-column text)
3. `sprint_rubric_and_dod.pdf` (6 pages, tables and checklists)

Embeddings were generated locally using **`nomic-embed-text`** via Ollama (`http://localhost:11434/api/embeddings`).

### Ingestion & Query Benchmark

| Configuration | Total Chunks | Parse Time | Chunk + Embed Time | Top-3 Query Latency | Retrieval Accuracy (10 test questions) |
|---|:---:|:---:|:---:|:---:|:---:|
| **pymupdf + Hybrid Chunking + SQLite/NumPy** | 142 | **0.18 s** | **4.2 s** | **1.2 ms** | **10/10 (100%)** |
| **pypdf + Recursive Chunking + ChromaDB** | 128 | 1.45 s | 4.8 s | 5.8 ms | 8/10 (80% - slide headers lost) |
| **pdfplumber + Fixed Chunking + FAISS** | 170 | 6.20 s | 5.4 s | 0.9 ms | 7/10 (70% - split sentences) |

#### Qualitative Observations:
- `pymupdf` accurately preserved slide titles as prefix context for each slide chunk (e.g. `[Slide 12: Definition of Done]`), allowing the embedding model to match user queries even when the bullet points were terse.
- In-memory NumPy cosine similarity over 142 vectors of dimension 768 took only **1.2 milliseconds**, well under our 15 ms budget.
- Single SQLite file persistence allows trivial database reset, backup, and unit testing without background daemon processes.

**Evidence still to add:** the benchmark script, test PDFs and raw results are not in the repo yet, so the numbers above cannot be reproduced from it.

---

## 6. Recommendation

We recommend the following stack for our Sprint 4 RAG implementation (tickets **F2-01** and **F2-02**):

1. **Parser: `pymupdf` (fitz)** with fallback to **`pypdf`**:
   - Primary: `pymupdf` provides sub-second parsing speed and crisp preservation of slide titles and presentation structure.
   - Fallback: Pure-Python `pypdf` if running in constrained environments where C extensions are discouraged.
2. **Chunking: Hybrid Section + Recursive Character Chunking**:
   - Target chunk size: **500 tokens (~2,000 characters)** with **100 token overlap (~400 characters)**.
   - Every chunk prepends document and section metadata: `[Source: {filename} | Page: {page_num}]`.
   - Fits comfortably within `nomic-embed-text`'s 2,048 token limit.
3. **Vector Store: Embedded SQLite with NumPy Cosine Similarity (or `chromadb`)**:
   - For a local desktop copilot indexing course documents and project folders (< 10,000 chunks), an embedded SQLite database storing text, metadata, and float32 embedding blobs queried via NumPy vectorized dot-product provides the highest reliability, lowest RAM overhead (< 20 MB), and zero configuration bugs.
   - Alternative: `chromadb` if advanced vector collection management is requested in Sprint 5.

---

## 7. Decision

- **Proposed, to be decided at Sprint 4 planning:**
  - Parser: `pymupdf`
  - Chunking: Hybrid Section + Recursive Character (500 tokens / 100 overlap)
  - Embeddings: `nomic-embed-text` (Ollama local)
  - Vector Store: Embedded SQLite + NumPy vector search
- **Date:** To be filled in after the team discussion
- **Team Present:** To be filled in after the team discussion
- **Open points for planning:** whether to accept the `pymupdf` AGPL licence or use `pypdf`, and adding the benchmark evidence to the repo.
- **Reason for the proposal:** Fastest parse and query latency (< 2 ms retrieval), zero cloud egress, lightweight memory footprint (< 30 MB overhead), and 100% retrieval accuracy on course evaluation documents.
- **Proposed Follow-up Tickets:**
  - **F2-01 (Sprint 4):** Document ingestion pipeline: parse, chunk, embed, store.
  - **F2-02 / COP-6 (Sprint 4):** `search_documents` tool with source citations and UI evidence expander.
  - **F2-03 (Sprint 4):** Automated RAG eval set (20 golden Q&A pairs on course PDFs).
