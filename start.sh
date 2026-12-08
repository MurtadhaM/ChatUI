#!/usr/bin/env bash
# ChatUI launcher - installs dependencies on first run, builds the frontend,
# then starts the backend (which serves the built UI) on http://localhost:8000
set -e
cd "$(dirname "$0")"

command -v python >/dev/null || { echo "Python is required."; exit 1; }
command -v npm >/dev/null || { echo "Node.js/npm is required."; exit 1; }

echo "[1/3] Installing backend dependencies..."
( cd backend && python -m pip install -q -r requirements.txt && python scripts/seed_samples.py )

echo "[2/3] Building frontend..."
( cd frontend && [ -d node_modules ] || npm install; npm run build )

echo "[3/3] Starting ChatUI on http://localhost:8000 ..."
cd backend && exec python -m uvicorn app.main:app --port 8000
