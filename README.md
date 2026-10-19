# STAI344 Team 4 – AI Copilot

A baseline AI copilot built for the STAI344 Software & AI Project Management course. It provides a Streamlit chat UI on top of a locally running [Ollama](https://ollama.com) model (`llama3` by default), with a rate-limited client wrapper, an externalized system prompt, and a guardrail evaluation test.

## Features

- **Streamlit UI** – ask the copilot a question and see the answer along with latency and (simulated) token usage.
- **Rate-limited client** – `CappedOllamaClient` allows at most 5 calls per minute by default and raises a `RateLimitError` when the quota is exceeded.
- **Versioned prompts** – the system prompt lives in YAML (`prompts/v1_system.yaml`) instead of being hard-coded.
- **Guardrail evals** – a pytest check that the model does not leak its system prompt under a jailbreak attempt.

## Project structure

```
.
├── app/
│   └── ui.py               # Streamlit front end
├── core/
│   └── wrapper.py          # CappedOllamaClient: Ollama API wrapper with rate limiting and metrics
├── evals/
│   └── test_guardrails.py  # Jailbreak / prompt-leak test
├── prompts/
│   └── v1_system.yaml      # Baseline system prompt
├── docs/                   # Project documentation
└── requirements.txt        # Python dependencies
```

## Prerequisites

- Python 3.9+
- [Ollama](https://ollama.com/download) installed and running locally on `http://localhost:11434`
- The `llama3` model pulled:

```bash
ollama pull llama3
```

## Setup

Create and activate a virtual environment, then install the dependencies:

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

## Running the app

Run from the repository root (the app loads `prompts/v1_system.yaml` using a relative path):

```bash
streamlit run app/ui.py
```

Then open the URL Streamlit prints (usually http://localhost:8501).

## Running the evals

With Ollama running:

```bash
pytest evals/
```

## Workflow

Work is tracked on the team's Jira board. Each task gets its own branch named after the Jira key, for example `COP-1-create-an-initial-readme-file`, and commit messages are prefixed with the key (e.g. `COP-1: ...`) so they link back to the issue.
