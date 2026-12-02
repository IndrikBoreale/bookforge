#!/usr/bin/env bash
# Starts LanguageTool (Docker), backend and frontend.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "ANTHROPIC_API_KEY=" > .env
  echo "Note: .env created. Please add your ANTHROPIC_API_KEY (open -e .env), then start again."
fi

if command -v docker >/dev/null 2>&1; then
  docker compose up -d languagetool || echo "Warning: LanguageTool could not be started (is Docker running?)."
else
  echo "Warning: Docker not found, spell check is disabled."
fi

# Install backend packages before both processes start: the backend and the frontend's
# predev step (which generates src/api.gen.ts from the backend) both use this environment.
(cd backend && uv sync -q)
(cd backend && uv run uvicorn app.main:app --port 8000) &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT

cd frontend
[ -d node_modules ] || npm install
npm run dev -- --open
