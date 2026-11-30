#!/usr/bin/env bash
# Startet LanguageTool (Docker), Backend und Frontend.
set -euo pipefail
cd "$(dirname "$0")"

if [ ! -f .env ]; then
  echo "ANTHROPIC_API_KEY=" > .env
  echo "Hinweis: .env angelegt. Bitte ANTHROPIC_API_KEY eintragen."
fi

if command -v docker >/dev/null 2>&1; then
  docker compose up -d languagetool || echo "Warnung: LanguageTool konnte nicht gestartet werden."
else
  echo "Warnung: Docker nicht gefunden, Rechtschreibprüfung ist deaktiviert."
fi

(cd backend && uv sync -q && uv run uvicorn app.main:app --port 8000) &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT

cd frontend
[ -d node_modules ] || npm install
npm run dev -- --open
