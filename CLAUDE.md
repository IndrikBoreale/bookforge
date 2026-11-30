# BookForge: Arbeitsregeln für Claude

## Git und Pull Requests
- Niemals direkt auf `main` committen oder pushen. Jede Änderung läuft über einen eigenen Branch und eine Pull Request.
- Pull Requests **niemals selbst mergen**, auch nicht, wenn GitHub es technisch erlaubt (das Repo läuft auf GitHub Free, dort wird die Branch-Regel nicht erzwungen). Gemergt wird ausschließlich vom Repo-Owner nach seinem Approval.
- Kein Force-Push auf `main`.

## Daten
- `data/`, `.env`, Referenzbücher, Manuskripte und Modellgewichte niemals committen.

## Code
- Backend: `cd backend && uv run ruff format . && uv run ruff check . && uv run pytest`
- Frontend: `cd frontend && npm run lint && npm run build`
- Texte in der Oberfläche immer über i18n-Keys in `frontend/src/i18n/de.json` und `en.json`, nie fest verdrahtet. Fehler aus dem Backend als `{code, params}` (siehe `backend/app/errors.py`).
- Plan, Entscheidungen und Meilensteine: `docs/ROADMAP.md` (zuerst lesen). Den Stand dort bei jedem Meilenstein aktualisieren.
