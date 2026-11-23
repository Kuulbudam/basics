#!/bin/bash
# Start Basics (macOS / Linux). Run from this folder:   ./run.sh
cd "$(dirname "$0")"

if [ ! -d .venv ]; then
  echo "Creating the Python environment (first run only)..."
  python3 -m venv .venv
fi
source .venv/bin/activate
pip install -q -r requirements.txt

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi

python -m app.cli migrate

echo ""
echo "Basics is starting at http://127.0.0.1:8000"
echo "(first time? load demo data with:  python -m app.cli seed-demo --reset)"
echo ""
exec uvicorn app.main:app --reload --port 8000
