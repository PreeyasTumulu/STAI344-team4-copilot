# Local Setup Guide

Step by step guide to get the AI Copilot running on your machine.

## 1. Prerequisites

| Tool | Version | Check |
|---|---|---|
| Python | 3.10 or newer (CI uses 3.11) | `python3 --version` |
| Git | any recent version | `git --version` |
| Ollama | latest | `ollama --version` |

> Python 3.9 will not work. LangGraph 1.x needs Python 3.10 or newer.

## 2. Install Ollama

- **macOS:** download from https://ollama.com/download or run `brew install ollama`
- **Windows:** download the installer from https://ollama.com/download
- **Linux:** `curl -fsSL https://ollama.com/install.sh | sh`

Start the server (the desktop app starts it automatically):

```bash
ollama serve
```

Check it is running:

```bash
curl http://localhost:11434/api/tags
```

## 3. Pull the models

The default models come from `config/models.yaml` (chosen in [R1](research/R1-local-models.md)). Pull all four (about 9.5 GB in total):

```bash
ollama pull qwen2.5:7b
```

```bash
ollama pull llama3.2:3b
```

```bash
ollama pull nomic-embed-text
```

```bash
ollama pull qwen3:4b-instruct
```

| Role | Model | Size | Used for |
|---|---|---|---|
| chat (default) | `qwen2.5:7b` | 4.7 GB | Copilot answers and workspace tool calls (confirmed in COP-80) |
| chat (optional) | `qwen3:8b` | 5.1–8.0 GB | Higher-RAM option (`ollama pull qwen3:8b`, selectable in Settings) |
| extract | `qwen3:4b-instruct` | 2.5 GB | Reading vendor emails: intent, amounts, due dates (COP-105) |
| fast | `llama3.2:3b` | 2.0 GB | Quick tasks; also the low-RAM option for chat |
| embed | `nomic-embed-text` | 0.3 GB | Document search (RAG) |

Less than 16 GB RAM? Use the fast model for chat: set `OLLAMA_MODEL=llama3.2:3b` in `.env` (step 7). Have 24+ GB RAM and want `qwen3:8b`? Run `ollama pull qwen3:8b` and pick it in Settings (or set `OLLAMA_MODEL=qwen3:8b`).

Check they are installed:

```bash
ollama list
```

## 4. Clone the repository

```bash
git clone https://github.com/PreeyasTumulu/STAI344-team4-copilot.git
cd STAI344-team4-copilot
```

## 5. Create a virtual environment

### One command (recommended)

The setup script does steps 5 to 7 and then runs the unit tests, the same ones CI runs. It
creates `.venv` if it isn't there, installs `requirements.txt`, and copies `.env.example` to
`.env` if you don't have one yet. Run it again any time `requirements.txt` changes.

**Windows (PowerShell)**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\dev_setup.ps1
```

**macOS / Linux**

```bash
sh scripts/dev_setup.sh
```

Then activate the venv (`.venv\Scripts\Activate.ps1` or `source .venv/bin/activate`) and go to
step 8. To do it by hand instead, follow the rest of this section and steps 6 and 7.

### By hand

**macOS / Linux**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

**Windows (PowerShell)**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

## 6. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

## 7. Environment variables

```bash
cp .env.example .env
```

| Variable | Default | Meaning |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Where Ollama is running |
| `OLLAMA_MODEL` | empty → `qwen2.5:7b` | Chat model. Empty means `roles.chat` in `config/models.yaml` |
| `OLLAMA_FAST_MODEL` | empty → `llama3.2:3b` | Fast model. Empty means `roles.fast` |
| `OLLAMA_EMBED_MODEL` | empty → `nomic-embed-text` | Embedding model. Empty means `roles.embed` |
| `OLLAMA_TIMEOUT_SECONDS` | `60` | Max wait for one model response |
| `RATE_LIMIT_PER_MINUTE` | `30` | Max LLM calls per minute |
| `MAX_AGENT_STEPS` | `3` | Max agent and tool loop steps |
| `CLOUD_ENABLED` | `false` | Turns on the Groq and OpenRouter providers |
| `GROQ_API_KEY` | empty | Groq key, from [console.groq.com/keys](https://console.groq.com/keys) |
| `OPENROUTER_API_KEY` | empty | OpenRouter key, from [openrouter.ai/keys](https://openrouter.ai/keys) |

> `config/models.yaml` is the one place the default models are set. Only put a model in `.env` to override it on your machine. `.env` is in `.gitignore`, never commit it.

### Cloud models (optional)

The copilot runs on the local model unless you turn cloud on. To use Groq or OpenRouter:

1. Put your keys in `.env` and set `CLOUD_ENABLED=true`. Keys go in `.env` only, never in `config/models.yaml` or code.
2. The models come from R5 and live under `cloud:` in `config/models.yaml`: Groq `openai/gpt-oss-20b`, and OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` with `openrouter/free` as its backup.
3. In code, `get_client("groq")` or `get_client("openrouter")` from `core.llm` returns a client with the same `generate()` and result as `OllamaClient`.
4. **Automatic fallback (COP-7):** with cloud on, the copilot answers with the local model first. If it fails (Ollama down, model not pulled, HTTP error) or sends no first token within `local_first_token_timeout_seconds` (10 s), it retries on the providers in `fallback_order` (Groq, then OpenRouter), skipping any without a key. The answer then shows the cloud notice, the metrics line says which model answered and what it fell back from, and the switch is logged as a warning.

Privacy settings to turn on before you send personal documents (R5, section 6):

- **Groq:** turn on zero data retention in Data Controls.
- **OpenRouter:** turn on the training opt-out in your privacy settings. Free routes have no zero-retention guarantee.

Answers from cloud models leave your computer and need an internet connection.

### Google Calendar and Gmail (optional)

Follow [google-setup.md](google-setup.md). It covers the OAuth client file, signing in once in
the browser, and fixes for common errors.

## 8. Run the app

Run from the repository root:

```bash
streamlit run app/main.py
```

Open http://localhost:8501 in the browser. Use the sidebar to switch between the Chat, Today, Documents and Settings pages.

## 9. Run the tests

Run them with the venv active, so pytest uses the project's packages:

```bash
pytest evals/ -v
```

With coverage, as CI runs it:

```bash
pytest evals/ --cov=core --cov=app --cov-report=term
```

- If a package from `requirements.txt` is missing, pytest stops before collecting and lists the missing packages. Usually it means the venv isn't active; otherwise rerun the setup script.
- `test_app_pages.py` loads every Streamlit page with `AppTest` against the seeded demo workspace in a temporary folder (`BICHOLIA_DATA_DIR`), so it never touches `data/` and does not need Ollama.
- `test_graph.py` uses a scripted model and does not need Ollama.
- `test_guardrails.py` calls the real model. It is skipped when Ollama is not running or the chat model is not pulled, and the skip message names the model to pull. See why with `pytest evals/test_guardrails.py -v -rs`.

## 10. Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `Failed to connect to local Ollama. Ensure daemon is running` | Ollama server not started | Run `ollama serve` |
| `Model 'qwen2.5:7b' not found in Ollama. Run: ollama pull qwen2.5:7b` | Model not pulled | Run the `ollama pull` command from the message |
| Sidebar says the model is not found, but you pulled `llama3` | An old `.env` still has `OLLAMA_MODEL=llama3` | Remove that line (or set it to empty) so `config/models.yaml` is used |
| `RateLimitError: API quota exceeded` | More than 5 calls in 1 minute | Wait a minute and try again |
| `FileNotFoundError: prompts/v1_system.yaml` | Streamlit not run from repo root | Run `streamlit run app/main.py` from repo root |
| `pip install` fails on `langgraph` | Python older than 3.10 | Install Python 3.10 or newer and recreate `.venv` |
| `pytest` says `Missing packages: ...` | Tests run outside the venv, or `requirements.txt` changed | Activate `.venv`, or rerun `scripts/dev_setup.ps1` / `scripts/dev_setup.sh` |
| `pyarrow requires NumPy 2.0 or newer` on the Vendors or Events page | pyarrow 26+ installed next to Streamlit 1.32 (which needs NumPy 1) | Rerun the setup script; `requirements.txt` pins `pyarrow<26` |
