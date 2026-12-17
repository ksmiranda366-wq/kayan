#!/usr/bin/env bash
# Abre a LENIX neste computador (Linux ou macOS). Precisa de Python 3.11 ou mais novo.
set -e
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
. .venv/bin/activate
pip install -q -r backend/requirements.txt
if [ ! -f frontend/dist/index.html ]; then (cd frontend && npm install && npm run build); fi
echo "LENIX em http://localhost:8000  (Ctrl+C encerra)"
cd backend && exec python -m uvicorn app.main:app --port 8000
