#!/usr/bin/env bash
# Starts LanguageTool (Docker), backend and frontend.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "ANTHROPIC_API_KEY=" > .env
  echo "Note: .env created. Please add your ANTHROPIC_API_KEY (open -e .env), then start again."
fi

if command -v docker >/dev/null 2>&1; then
  echo "Starting LanguageTool (spell check). The first start downloads several hundred MB and can take some minutes."
  # Docker reports the download on stderr: never hide it, or the window stays empty meanwhile.
  docker compose up -d languagetool || echo "Warning: LanguageTool could not be started (is Docker running?). Spell check is disabled."
else
  echo "Warning: Docker not found, spell check is disabled."
fi

# Install backend packages before both processes start: the backend and the frontend's
# predev step (which generates src/api.gen.ts from the backend) both use this environment.
echo "Checking the backend packages. After an update, new ones are downloaded."
(cd backend && uv sync)
echo "Starting BookForge. The browser opens by itself."
(cd backend && uv run uvicorn app.main:app --port 8000) &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT

cd frontend
# Install when node_modules is missing or older than package.json / package-lock.json
# (npm writes node_modules/.package-lock.json on every install). "npm ci", not "npm install":
# that one can rewrite package-lock.json, and the next "git pull" then refuses to update.
stamp=node_modules/.package-lock.json
if [ ! -f "$stamp" ] || [ package.json -nt "$stamp" ] || { [ -f package-lock.json ] && [ package-lock.json -nt "$stamp" ]; }; then
  npm ci
fi
npm run dev -- --open
