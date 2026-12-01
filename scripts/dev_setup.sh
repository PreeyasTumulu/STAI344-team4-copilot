#!/usr/bin/env sh
# One-command dev setup for macOS and Linux (COP-73). Run from anywhere:
#   sh scripts/dev_setup.sh
# Creates .venv in the repo root (if missing), installs requirements.txt, copies .env.example to
# .env (if missing) and runs the unit tests, the same ones CI runs.
set -e
cd "$(dirname "$0")/.."

PY=""
for cmd in python3 python; do
    if command -v "$cmd" >/dev/null 2>&1 && "$cmd" -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"; then
        PY="$cmd"
        break
    fi
done
if [ -z "$PY" ]; then
    echo "Python 3.10 or newer not found. Install it from https://www.python.org/downloads/" >&2
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    echo "Creating .venv with $PY"
    "$PY" -m venv .venv
fi

.venv/bin/python -m pip install --upgrade pip --quiet
.venv/bin/python -m pip install -r requirements.txt --quiet

if [ ! -f .env ]; then
    cp .env.example .env
    echo "Created .env from .env.example"
fi

.venv/bin/python -m pytest evals/ -q

echo
echo "Done. Activate the venv with:  source .venv/bin/activate"
echo "Run the app with:               streamlit run app/main.py"
