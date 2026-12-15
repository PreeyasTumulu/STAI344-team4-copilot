#!/usr/bin/env sh
# One-command setup for Bicholia on macOS and Linux (COP-118):  sh scripts/setup.sh
# Checks Python and Ollama, creates .venv, installs requirements, pulls the two models, seeds the
# demo workspace into data/demo and prints the run command. Safe to run again.
set -e
cd "$(dirname "$0")/.."

PY=""
for cmd in python3.12 python3.11 python3 python; do
    if command -v "$cmd" >/dev/null 2>&1 && "$cmd" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"; then
        PY="$cmd"; break
    fi
done
[ -n "$PY" ] || { echo "Python 3.10 or newer (3.11 recommended) not found: https://www.python.org/downloads/" >&2; exit 1; }
command -v ollama >/dev/null 2>&1 || { echo "Ollama not found: https://ollama.com/download (install it, start it, run this again)" >&2; exit 1; }
ollama list >/dev/null 2>&1 || { echo "Ollama is installed but not running. Start the Ollama app, then run this again." >&2; exit 1; }

[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/python -m pip install --upgrade pip --quiet
.venv/bin/python -m pip install -r requirements.txt --quiet
[ -f .env ] || cp .env.example .env

ollama pull qwen2.5:7b
ollama pull nomic-embed-text

if [ -f data/demo/bicholia.db ]; then
    echo "Demo data already in data/demo, leaving it as it is."
else
    .venv/bin/python scripts/seed_demo.py
fi

echo
echo "Ready. Start Bicholia with:"
echo "  BICHOLIA_DATA_DIR=data/demo .venv/bin/streamlit run app/main.py"
