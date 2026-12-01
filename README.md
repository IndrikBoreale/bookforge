# BookForge

Lokales Tool, das mit deinem Stil, deinem Script und deinen Vorgaben Bücher Kapitel für Kapitel schreibt. Jedes Kapitel wird von dir freigegeben, bevor das nächste entsteht. Figuren, Orte und Begriffe, die das Tool erfindet, landen in einer Wissensbasis (Story Bible) und gelten für alle folgenden Kapitel. Der Export ist für Kindle Create und KDP optimiert.

Oberfläche: Deutsch und Englisch. Buch-Output: primär Deutsch, mit Übersetzung ins Englische.

## Voraussetzungen

| Was | Wofür | Bezug |
|---|---|---|
| Python-Paketmanager **uv** | Backend | https://docs.astral.sh/uv/ |
| **Node.js 22** | Oberfläche | https://nodejs.org |
| **Docker Desktop** | Rechtschreibprüfung (LanguageTool) | https://www.docker.com/products/docker-desktop/ |
| **Anthropic API-Key** | Texte schreiben und prüfen | https://console.anthropic.com unter "API Keys" |

Pandoc für den EPUB-Export wird automatisch als Python-Paket installiert.

Beim ersten Hochladen in die Bibliothek lädt BookForge einmalig ein Embedding-Modell (ca. 220 MB, von HuggingFace) nach `data/models/`. Damit findet das Tool später passende Beispielpassagen aus deinen Texten. Ohne Internet funktioniert alles andere weiter, nur die Beispielsuche ist dann deaktiviert.

## Start

```bash
git clone git@github.com:IndrikBoreale/bookforge.git
cd bookforge
./start.sh             # Mac/Linux
```

Unter Windows genügt ein Doppelklick auf `start.cmd` im Ordner `bookforge`. Die Datei `start.ps1` öffnet sich per Doppelklick nur im Editor.

Beim ersten Start legt das Skript die Datei `.env` an. Trag dort deinen API-Key ein (`ANTHROPIC_API_KEY=sk-ant-...`) und starte neu. Optionale Einstellungen in `.env`:

```
BOOKFORGE_MODEL_WRITER=claude-opus-5-5
BOOKFORGE_MODEL_ANALYSIS=claude-opus-5-5
BOOKFORGE_DATA=./data
LANGUAGETOOL_URL=http://localhost:8010
BOOKFORGE_SYNC_REPO=https://github.com/<name>/bookforge-context.git
```

Danach öffnet sich die Oberfläche unter http://localhost:5173.

## Daten

Alle Bücher, Referenztexte und Datenbanken liegen im Ordner `data/` (anpassbar über `BOOKFORGE_DATA`). Dieser Ordner ist von Git ausgeschlossen. Urheberrechtlich geschützte Referenzbücher und deine Manuskripte landen so nie im Repo.

Gelernte Regeln, eigene Texte und Stilvorlagen kannst du über ein eigenes privates GitHub-Repo mit deinen anderen Geräten teilen. Anleitung: [docs/sync.md](docs/sync.md).

## Entwicklung

```bash
cd backend && uv run pytest && uv run ruff check .
cd frontend && npm run lint && npm run build
```

Änderungen am Tool laufen ausschließlich über Pull Requests, die der Repo-Owner freigeben muss.

## Meilensteine

- [x] M0 Grundgerüst, CI, Repo-Regeln
- [x] M1 Projekte, Script-Import, Story Bible
- [x] M2 Bibliothek und Stilprofil
- [x] M3 Kapitel-Pipeline mit Freigabe
- [x] M4 Kapitel-Prüfungen
- [x] M5 Finale Prüfungen und Kindle-Create-Export
- [x] M6 Übersetzung DE nach EN
- [x] M7 Lernen aus Feedback
- [x] M8 Fine-Tuning (Anleitung: docs/stilmodell.md)
- [x] M9 Genre pro Projekt (Fantasy/SciFi), Genre-Richtlinien und Stilmodell je Genre (docs/GENRES.md)
- [x] M10 Kontext-Sync zwischen Geräten (Anleitung: docs/sync.md)
