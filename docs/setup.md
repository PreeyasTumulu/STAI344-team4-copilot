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

## 3. Pull the model

The app uses `llama3` by default (about 4.7 GB):

```bash
ollama pull llama3
```

Check it is installed:

```bash
ollama list
```

## 4. Clone the repository

```bash
git clone https://github.com/PreeyasTumulu/STAI344-team4-copilot.git
cd STAI344-team4-copilot
```

## 5. Create a virtual environment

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
| `OLLAMA_MODEL` | `llama3` | Model used by the copilot |
| `OLLAMA_TIMEOUT_SECONDS` | `60` | Max wait for one model response |
| `RATE_LIMIT_PER_MINUTE` | `5` | Max LLM calls per minute |
| `MAX_AGENT_STEPS` | `3` | Max agent and tool loop steps |
| `CLOUD_ENABLED` | `false` | Turns on the Groq and OpenRouter providers |
| `GROQ_API_KEY` | empty | Groq key, from [console.groq.com/keys](https://console.groq.com/keys) |
| `OPENROUTER_API_KEY` | empty | OpenRouter key, from [openrouter.ai/keys](https://openrouter.ai/keys) |

> Note: the current code still uses hard coded values. These variables will be read by the code once the Ollama client (COP-9) is updated. `.env` is in `.gitignore`, never commit it.

### Cloud models (optional)

The copilot runs on the local model unless you turn cloud on. To use Groq or OpenRouter:

1. Put your keys in `.env` and set `CLOUD_ENABLED=true`. Keys go in `.env` only, never in `config/models.yaml` or code.
2. The models come from R5 and live under `cloud:` in `config/models.yaml`: Groq `openai/gpt-oss-20b`, and OpenRouter `nvidia/nemotron-3-ultra-550b-a55b:free` with `openrouter/free` as its backup.
3. In code, `get_client("groq")` or `get_client("openrouter")` from `core.llm` returns a client with the same `generate()` and result as `OllamaClient`.

Privacy settings to turn on before you send personal documents (R5, section 6):

- **Groq:** turn on zero data retention in Data Controls.
- **OpenRouter:** turn on the training opt-out in your privacy settings. Free routes have no zero-retention guarantee.

Answers from cloud models leave your computer and need an internet connection.

## 8. Run the app

Run from the repository root:

```bash
streamlit run app/ui.py
```

Open http://localhost:8501 in the browser.

## 9. Run the tests

```bash
pytest evals/ -v
```

- `test_agent_graph.py` uses a mock client and does not need Ollama.
- `test_guardrails.py` calls the real model. It is skipped when Ollama is not running.

## 10. Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `Failed to connect to local Ollama. Is it running?` | Ollama server not started | Run `ollama serve` |
| `404 Client Error: Not Found for url: .../api/generate` | Model not pulled | Run `ollama pull llama3` (tracked in COP-13) |
| Empty answer in LangGraph mode | Ollama not running, error is not shown yet | Start Ollama (tracked in COP-13) |
| `RateLimitError: You have exceeded your API quota` | More than 5 calls in 1 minute | Wait a minute and try again |
| `FileNotFoundError: prompts/v1_system.yaml` | Streamlit not run from repo root | Run `streamlit run app/ui.py` from repo root |
| `pip install` fails on `langgraph` | Python older than 3.10 | Install Python 3.10 or newer and recreate `.venv` |
