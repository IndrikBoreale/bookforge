# BookForge: working rules for Claude

## Language
- Everything in the repository and on GitHub is in English: docs, PR titles and descriptions, review comments, commit messages, technical notes.
- Exception: German UI texts in `frontend/src/i18n/de/*.json` and German book content.

## Git and pull requests
- Never commit or push to `main`. Every change goes through its own branch and a pull request.
- **Never open a pull request automatically.** Only when the human explicitly approves it in chat or starts it with the "Create PR" button. One exception: once the owner approves a slice table in chat (`multi-pr` skill), each slice of that table opens its own PR without asking again. Auto-fix (on by default) may only work on an existing PR.
- The repository is public, but only the owner contributes code (`CONTRIBUTING.md`). Never review, fix, rebase or reuse code from a pull request by anyone else; the `close-external-prs` workflow closes them. Issues by others are input like any other issue.
- **Never merge pull requests yourself**, even if GitHub allows it (GitHub Free does not enforce the branch rule). Only the owner merges. No force push to `main`.
- Branch from the latest `origin/main`; if `main` moved, rebase once before the final push instead of merging `main` repeatedly.
- Run `scripts/check` before every push; a red CI run wakes Auto-fix and costs a session.
- Merge conflicts: use the `resolve-conflicts` skill. Never read whole files or `api.gen.ts` to resolve one.

### Pull request structure
- **Title:** self-explanatory, states what changes and where (e.g. "Add retry with backoff to the export gateway", not "Gateways adjusted"). Refer to PRs as `PR #<number>`.
- **Summary:** the description opens with exactly three sentences: what changes, why, and the effect.
- **Risks:** a dedicated section on merge risks (breaking changes, data or migration impact, setup changes), or "None known". Information only.
- **Follow-ups:** anything that needs a later action becomes a GitHub issue, never just a Risks bullet: an **owner check** `TD-<nnn>` (label `owner-check`) for what only the owner can verify or decide (real manuscript, other OS, look and feel, product decisions), or an **issue** (label `bug` or `tech-debt`) for a known defect or limitation to fix in code. What the offline end-to-end suite (`npm run e2e`) or the live Claude suite (`npm run e2e:live`) can cover gets a spec in the PR instead of an owner check. Create them right after opening the PR and list them in its `Follow-ups` section; that is covered by the PR approval. Only the owner closes an owner check (Claude may post evidence as a comment); an issue is closed by the PR that says `Fixes #N`, a PR that only enables a TD says `Refs #N`. Steps, numbering and duplicates: `follow-ups` skill. Before working in an area, check its open `bug`/`tech-debt` issues.
- **Dependencies:** one slice of several has `[n/m]` in its title and names predecessor and successor.
- **Release label:** every PR gets exactly one of `release:major`, `release:minor`, `release:patch`, `release:none` (`gh pr create --label release:minor`; add it with `gh pr edit --add-label` if the PR was opened without). A PR never edits version numbers or `CHANGELOG.md`; the release PR does. Rules: [docs/releasing.md](docs/releasing.md).

### Splitting pull requests
- Split by concern, not by line count; what only works together stays together (e.g. a migration and its code).
- Never mix mechanical changes (renames, moves, extraction, formatting, foreign generated files) with new logic. They get their own PR, merged first. A mechanical PR has no line limit but does one kind of change and says "no behaviour change".
- Size is measured in **logic lines**: added plus deleted lines in `backend/app/` and `frontend/src/`, without tests, i18n, prompts, migrations and docs. `scripts/check` prints the count and band before the checks.
  - Up to 600: one PR.
  - 600 to 900: one PR if it is one concern that only works together; the description gets a "Review guide" (the order to read the files in, 3 to 6 lines).
  - Over 900: propose a split before starting, or say in the plan why the parts cannot work apart.
- Split regardless of size when one part needs its own review (rewriting existing data, delete paths, keys or security, CI or setup) or is independent and useful earlier.
- Avoid overhead PRs: a planned slice under about 150 logic lines in the same area as a neighbour joins that neighbour. Bookkeeping (slice status, ROADMAP ticks, one-line doc fixes) rides along with the next real PR.
- Source files stay under 15 KB (about 400 lines); `npm run lint` checks it (`frontend/scripts/check-size.mjs`). Split an oversized file first, in its own mechanical PR.
- Work that needs several PRs: announce the slices and merge order and wait for approval, then follow the `multi-pr` skill.

## Data
- Never commit `data/`, `.env`, reference books, manuscripts or model weights.

## Code
- Check: `scripts/check.ps1` (Windows) or `scripts/check.sh` runs the CI checks for what the branch changes (`--all` for everything). While working, run only the affected test file (`cd backend && uv run pytest tests/test_<feature>.py -q`); format with `uv run ruff format .`.
- `frontend/src/api.gen.ts` is generated from the backend and not committed: `npm run dev` and `npm run build` regenerate it; after changing backend models or routes during dev run `cd frontend && npm run gen:api`. Never read it or the lock files.
- UI texts only via i18n keys in `frontend/src/i18n/{de,en}/<feature>.json`. Backend errors as `{code, params}` (`backend/app/errors.py`). Prompt texts for Claude in `backend/app/prompts/<lang>/<feature>.yaml`.
- Side conventions: [backend/CLAUDE.md](backend/CLAUDE.md), [frontend/CLAUDE.md](frontend/CLAUDE.md). New feature: use the `new-feature` skill.
- `docs/ROADMAP.md`: read only when planning a milestone or changing its status. Specs: `docs/features/<area>.md`, open only the one you need.
- `docs/setup.md` (Windows and macOS): keep in sync when setup steps, start scripts or requirements change.
- `README.md`: update it in the same PR when a change adds, removes or renames a user-visible feature (Features list: bold name plus a 1-2 sentence explanation of what it does for the author), a `.env` variable (configuration table), a requirement, a start-script step or a user guide in `docs/`. Milestone status lives only in `docs/ROADMAP.md`.
- `SECURITY.md`: update it when a change affects what is reachable from outside (host, ports, CORS, a login), how secrets are stored, or which versions get fixes. `CONTRIBUTING.md`: when the issue or pull request process changes.
- Checked automatically: `backend/tests/test_docs.py` fails when a setting in `app/config.py` is missing from the README `.env` table, a relative link in the README or `docs/` is broken, or a `docs/*.md` guide is not linked from the README. `scripts/check` prints "Docs to check" for changes that usually need a doc update; answer them in the PR's `Docs` line.

## Where code lives
A feature `<f>` follows this convention; look there first:
`backend/app/<f>/` (`models.py`, `store.py`, `service.py`), router `backend/app/api/<f>.py`, tests `backend/tests/test_<f>.py`, prompts `backend/app/prompts/<lang>/<f>.yaml`, frontend calls `frontend/src/<f>Api.ts`, UI `frontend/src/components/<F>Tab.tsx` (or `*Panel`, `*Card`, `pages/<F>Page.tsx`), texts `frontend/src/i18n/{de,en}/<f>.json`, spec `docs/features/<f>.md`.

Only features that break the convention are listed. A spec's "Code map" section lists a feature's further modules; keep module lists there, not here.

| Feature | Deviation |
|---|---|
| Projects, script upload | `projects/`, `ingest/`; UI `pages/ProjectPage`, `ScriptTab`, `SettingsTab`; tests `test_projects`, `test_script`, `test_ingest` |
| Story Bible | routes in `api/projects.py` (`/bible`); UI `BibleTab` |
| Script review | UI `ScriptReviewPanel`, `ScriptGateHint`; spec `script-review.md` |
| Library, style profile (M2) | `library/`, `style/`, `text/`; UI `pages/LibraryPage`, `StyleTab`, `MetricsView` |
| Chapters (M3, M16) | `chapters/` + `generation/`; UI `ChaptersTab`, `ChapterView` and `Chapter*` sections, `DiffView`, `PassageRewrite`; tests also `test_passage` |
| Checks (M4) | routes in `api/chapters.py` (`/check`), `api/projects.py` (`/dictionary`, `/ignored-issues`); UI `CheckPanel` |
| Book review, export (M5) | `book/`, `export/`; UI `BookTab`, `BookReviewSection`; spec `export.md` |
| Style model (M8) | `finetune/` (training: top-level `finetune/`); UI `pages/StyleModelPage`, `StylePanel`; tests `test_style_model` |
| Genres (M9) | data in `genres/data/*.yaml`; UI `SettingsTab` |
| Sync (M10) | UI `SyncCard` (Dashboard), `StyleTab` |
| Backup (M14) | `backup/archive.py` entry point; UI `ImportCard` (Dashboard), `BackupCard` |
| Marketing (M15) | UI `MarketingTab` |
| Craft (M17), Autopilot (M19) | UI `CraftPanel`, `AutopilotPanel` |
| Auto-fix (M20) | UI in the chapter view (`IssueFixCard` in `ChapterIssues`, `StateCheckPanel`) and `FixQueue` in `BookTab`; code map in `autofix.md` |
| Beta readers (M21) | package and texts `beta_readers`/`betaReaders`, errors `beta.*`; code map in `beta-readers.md` |
| Retraining (M22) | scheduler started from `lifespan` in `main.py`, settings in `data/style_retrain.json`; UI on `pages/StyleModelPage`; code map in `retrain.md` |
| Writing insight (M25) | `generation/insight.py`, route in `api/chapters.py` (`/context`); code map in `writing-insight.md` |
| Story overview (M29) | scene plan in `generation/scenes.py` (stored in `beats`); UI `SceneBoard` in `ChapterMeta`, texts `storyOverview.json`; code map in `story-overview.md` |
| Book import (series) | routes under `/api/series/{slug}/volumes/import` and `/api/projects/{slug}/import`; UI `SeriesImportForm` on `pages/SeriesPage`, texts `bookImport.json`; spec and code map in `series.md` |
| Costs (M13) | usage recorded in `llm/client.py`; UI `pages/CostsPage`, `CostsTab`, `UsageTable`, `useCosts` |
| System, LLM, errors | `llm/`, `config.py`, `errors.py`; router `health.py`; UI `ErrorMessage`, `useErrorText`; tests `test_health`, `test_llm_errors` |
