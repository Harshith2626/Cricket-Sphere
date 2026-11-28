#!/usr/bin/env bash
# Cricket Academy — local run: venv + install + seed + uvicorn
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then python3 -m venv .venv; fi
source .venv/bin/activate
pip install -q -r requirements.txt
python -m backend.seed
echo "Starting on http://127.0.0.1:8000  (login: coach@demo.local / coach123)"
exec uvicorn backend.main:app --reload --port 8000
