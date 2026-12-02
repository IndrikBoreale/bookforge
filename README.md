# BookForge

BookForge is a tool that runs on your own computer and writes books chapter by chapter, using your writing style, your script and your rules. You approve every chapter before the next one is written. Characters, places and terms that BookForge invents go into a knowledge base (the Story Bible) and stay valid for all later chapters. The export is optimized for Kindle Create and KDP.

- **Interface:** German and English (switch in the top bar).
- **Book output:** primarily German, with a built-in translation to English.

## Which guide is for you?

| You are … | Read this |
|---|---|
| New to GitHub, the terminal or developer tools | **[Step-by-step setup guide](docs/setup.md)** for Windows and macOS. It explains every click. |
| Comfortable with Git, a terminal and installing developer tools | The [Quick start](#quick-start) below. |

## Requirements

| What | Used for | Where to get it |
|---|---|---|
| **uv** (Python package manager) | Backend. uv downloads the right Python (3.12) by itself. | https://docs.astral.sh/uv/ |
| **Node.js 22 LTS** or newer | User interface | https://nodejs.org |
| **Docker Desktop** (optional) | Spell and grammar check (LanguageTool) | https://www.docker.com/products/docker-desktop/ |
| **Anthropic API key** | Writing and checking text with Claude | https://console.anthropic.com → "API Keys" |
| **Git** (optional) | Cloning and updating, [context sync](docs/sync.md) | https://git-scm.com |

Pandoc (EPUB export) is installed automatically as a Python package.

The first time you upload a text to the library, BookForge downloads an embedding model once (about 220 MB, from HuggingFace) to `data/models/`. It is used to find matching example passages from your texts. Without internet access everything else keeps working; only the example search is disabled.

## Quick start

> The repository is private. You need to be invited as a collaborator by the owner first.

```bash
git clone https://github.com/IndrikBoreale/bookforge.git
cd bookforge
./start.sh             # macOS / Linux
```

On Windows, double-click `start.cmd` in the `bookforge` folder (or run `.\start.ps1` in PowerShell). Double-clicking `start.ps1` only opens it in an editor.

The start script:

1. creates `.env` on the first run,
2. starts LanguageTool via `docker compose` (skipped with a warning if Docker is not available),
3. starts the backend (FastAPI, port 8000) with `uv`,
4. installs the frontend dependencies if needed and starts Vite at http://localhost:5173 (opens in your browser).

After the first run, put your API key into `.env` (`ANTHROPIC_API_KEY=sk-ant-...`) and start again. Press `Ctrl+C` in the terminal to stop BookForge.

### Configuration (`.env`)

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | (empty) | Required. Your Anthropic API key. |
| `BOOKFORGE_MODEL_WRITER` | `claude-opus-5-5` | Model that writes chapters. |
| `BOOKFORGE_MODEL_ANALYSIS` | `claude-opus-5-5` | Model for checks and analysis. |
| `BOOKFORGE_MODEL_FAST` | `claude-haiku-5-5` | Fast model for small picks, e.g. locating the passage of a review finding. |
| `BOOKFORGE_DATA` | `./data` | Where books, texts and databases are stored. |
| `LANGUAGETOOL_URL` | `http://localhost:8010` | LanguageTool server. |
| `STYLE_MODEL_URL_FANTASY` | `http://localhost:8020` | Optional local style model for fantasy projects, see [docs/style-model.md](docs/style-model.md). |
| `STYLE_MODEL_URL_SCIFI` | `http://localhost:8021` | Optional local style model for science fiction projects. |
| `STYLE_MODEL_URL` | (empty) | If set, overrides both style model URLs. |
| `BOOKFORGE_SYNC_REPO` | (empty = off) | Private Git repo for the context sync, see [docs/sync.md](docs/sync.md). |
| `BOOKFORGE_SYNC_BRANCH` | `main` | Branch for the context sync. |
| `BOOKFORGE_DEVICE_NAME` | computer name | Device name shown in the sync. |

Changes to `.env` take effect after a restart.

### Error messages

What an error message in the app means and how to fix it (for example credits used up or context sync not set up): [docs/troubleshooting.md](docs/troubleshooting.md).

### Updating

```bash
git pull
```

Then start BookForge again. Your `data/` folder and `.env` are not touched by Git.

## Your data

All books, reference texts and databases live in the `data/` folder (configurable via `BOOKFORGE_DATA`). This folder is excluded from Git, so copyrighted reference books and your manuscripts never end up in the repository. Back this folder up regularly. Each project can also be exported as a single file and is backed up automatically after every chapter approval (project **Settings** tab, backup folder configurable).

Learned rules, your own texts and style templates can be shared with your other computers through a private GitHub repository of your own. Guide: [docs/sync.md](docs/sync.md).

## Documentation

- [Step-by-step setup on Windows and macOS](docs/setup.md)
- [Context sync between devices](docs/sync.md)
- [Local style model (fine-tuning)](docs/style-model.md)
- [Genre guide: fantasy and science fiction](docs/GENRES.md)
- [Roadmap and design decisions](docs/ROADMAP.md), feature specs in [docs/features/](docs/features/)

## Development

```bash
scripts/check.sh          # macOS/Linux; Windows: scripts\check.ps1
scripts/check.sh --all    # every check, not only the changed parts
```

- All changes go through pull requests, which the repository owner has to approve and merge. Never commit directly to `main`.
- UI texts always use i18n keys in `frontend/src/i18n/de/<feature>.json` and `en/<feature>.json`. Backend errors are returned as `{code, params}` (see `backend/app/errors.py`).
- Never commit `data/`, `.env`, reference books, manuscripts or model weights.

## Milestones

- [x] M0 Scaffolding, CI, repository rules
- [x] M1 Projects, script import, Story Bible
- [x] M2 Library and style profile
- [x] M3 Chapter pipeline with approval
- [x] M4 Chapter checks
- [x] M5 Whole-book checks and Kindle Create export
- [x] M6 Translation German to English
- [x] M7 Learning from feedback
- [x] M8 Fine-tuning (guide: [docs/style-model.md](docs/style-model.md))
- [x] M9 Genre per project (fantasy/sci-fi), genre guidelines and a style model per genre (see [docs/GENRES.md](docs/GENRES.md))
- [x] M10 Context sync between devices (guide: [docs/sync.md](docs/sync.md))
- [x] M14 Project backup and restore
- [x] M17 Editorial craft review per chapter
