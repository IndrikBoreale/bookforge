# BookForge: working rules for Claude

## Language
- Everything in the repository and on GitHub is written in English: documentation, PR titles, PR descriptions, review and PR comments, commit messages and technical notes.
- Exception: the German UI texts in `frontend/src/i18n/de/*.json` and German book content.

## Git and pull requests
- Never commit or push directly to `main`. Every change goes through its own branch and a pull request.
- **Never open a pull request automatically.** A pull request is only created when the human explicitly approves it in chat, or when they start it themselves with the "Create PR" button. This also applies when Auto-fix is active (it is on by default): Auto-fix may only work on a pull request that already exists, never open a new one.
- **Never merge pull requests yourself**, even if GitHub technically allows it (the repository runs on GitHub Free, where the branch rule is not enforced). Only the repository owner merges, after their approval.
- No force push to `main`.
- Keep branches short-lived: branch from the latest `main` when the work starts, and if `main` moved, rebase once before the final push instead of merging `main` repeatedly. Re-check migration step numbers after the rebase.
- Run the lint, build and test commands from "Code" before every push; a red CI run wakes Auto-fix and costs a session.

### Resolving merge conflicts
Keep conflict resolution cheap: never read whole files to resolve a conflict.
- List the conflicted files with `git diff --name-only --diff-filter=U` and look only at the conflicted hunks (`git diff <file>`).
- Generated files are never read or merged by hand. `frontend/src/api.gen.ts` is marked `merge=binary` in `.gitattributes`, so it has no conflict markers: resolve everything else first, then run `cd frontend && npm run gen:api` and `git add frontend/src/api.gen.ts`.
- Append-only lists (roadmap and module-map rows, new i18n sections) keep both sides. In numbered lists, keep the incoming side's numbers and renumber this branch's entries after them.
- Recommended once per clone: `git config rerere.enabled true`, so Git replays a conflict resolution it has already seen.

### Pull request structure
Every pull request follows this structure:
- **Number:** PRs are referred to as `PR #<number>`. Numbering is sequential (the GitHub-assigned number); always reference PRs by it.
- **Title:** unambiguous and self-explanatory, stating what changes and where. No cryptic titles such as "Gateways adjusted"; prefer e.g. "Add retry with backoff to the export gateway".
- **Summary:** the description opens with exactly three sentences that make the core content of the PR clear (what changes, why, and the effect).
- **Merge risks:** a dedicated "Risks" section points the reviewer to the risks of merging this PR (e.g. breaking changes, data or migration impact, config or setup changes, affected areas without tests). If there are none known, say so explicitly.
- **Dependencies:** a PR that is one slice of several has `[n/m]` in its title and names its predecessor ("Depends on PR #N, merge after it") and successor.

### Splitting pull requests
- Split by concern, not by line count. What only works together stays together (e.g. a migration and the code that needs it).
- Never mix refactors or mechanical changes (renames, moves, i18n extraction, formatting, generated files other than the feature's own) with new logic, neither in the plan nor in a PR. They get their own PR, merged first.
- If a task mixes both, or the new logic exceeds about 500 lines, propose a split before starting.
- Keep source files under 15 KB (about 400 lines). If a change would push a file over, first split it along existing seams in its own mechanical PR (re-export to keep imports stable). `npm run lint` fails on new files over the limit (`frontend/scripts/check-size.mjs`, with an allowlist for old ones).

### Work that needs several pull requests
- Announce it before writing any code: list each slice (content, dependencies) and the required merge order, and wait for approval.
- Each slice is a vertical slice (one usable piece end to end) and runs in its own fresh session. Follow [docs/multi-pr.md](docs/multi-pr.md).

## Data
- Never commit `data/`, `.env`, reference books, manuscripts or model weights.

## Code
- Backend: `cd backend && uv run ruff format . && uv run ruff check . && uv run pytest`. While working, run only the affected test file, e.g. `uv run pytest tests/test_outline.py -q`; run the full backend and frontend commands once before pushing.
- Frontend: `cd frontend && npm run lint && npm run build`
- API types: `frontend/src/api.gen.ts` is generated from the backend's OpenAPI schema. After changing backend models or routes, run `cd frontend && npm run gen:api` and commit the result (CI fails if it is stale). Reviews skip it (marked `linguist-generated` in `.gitattributes`). Lock files and `api.gen.ts` are hidden from search and reads (`.ignore`, `.claude/settings.json`); regenerate them, never read them.
- UI texts always go through i18n keys in `frontend/src/i18n/de/<feature>.json` and `en/<feature>.json`, never hard-coded (`npm run lint` checks that both languages have the same keys). Backend errors as `{code, params}` (see `backend/app/errors.py`).
- Prompt and label texts for Claude live in `backend/app/prompts/<lang>/<feature>.yaml`, not in Python.
- Side-specific conventions: [backend/CLAUDE.md](backend/CLAUDE.md) and [frontend/CLAUDE.md](frontend/CLAUDE.md).
- Plan, decisions and milestones: `docs/ROADMAP.md`. Read it when planning a milestone or changing its status, not at every session start. Update the status there at every milestone. Feature specs: `docs/features/<area>.md`, open only the one you need.
- User-facing setup guide: `docs/setup.md` (Windows and macOS in one file). Keep it in sync when setup steps, start scripts or requirements change, for both systems.

## Module map

Backend paths are under `backend/app/`, routers under `backend/app/api/`, frontend files under `frontend/src/components/` unless marked `pages/`, tests under `backend/tests/`.

| Feature | Backend package | Router | Frontend | Tests | Spec |
|---|---|---|---|---|---|
| Projects, script upload | `projects/`, `ingest/` | `projects.py` | `pages/Dashboard`, `pages/ProjectPage`, `ScriptTab`, `SettingsTab` | `test_projects`, `test_script`, `test_ingest` | |
| Script review | `script_review/` | `script_review.py` | `ScriptReviewPanel`, `ScriptGateHint` | `test_script_review` | [script-review](docs/features/script-review.md) |
| Story Bible | `bible/` | `projects.py` (`/bible`) | `BibleTab` | `test_bible` | |
| Library, style profile (M2) | `library/`, `style/`, `text/` | `library.py`, `style.py` | `pages/LibraryPage`, `StyleTab`, `MetricsView` | `test_library`, `test_style`, `test_metrics`, `test_text_analysis` | |
| Chapters, planning workflow, logic fixes, diff, passage rewrite (M3, M3.1, M16) | `chapters/`, `generation/` | `chapters.py` | `ChaptersTab`, `ChapterView` (editor: `ChapterEditor`; actions: `useChapterActions`; sections: `ChapterHeader`, `ChapterIssues`, `ChapterMeta`, `ChapterCheckSection`, `ChapterRevise`, `ChapterProposals`, `ChapterVersions`, `ChapterApproval`), `DiffView`, `PassageRewrite` | `test_chapters`, `test_passage` | [chapters](docs/features/chapters.md) |
| Per-chapter checks (M4) | `checks/` | `chapters.py` (`/check`), `projects.py` (`/dictionary`, `/ignored-issues`) | `CheckPanel` | `test_checks` | [checks](docs/features/checks.md) |
| Book review, export (M5) | `book/`, `export/` | `book.py` | `BookTab` (review section: `BookReviewSection`) | `test_book` | [export](docs/features/export.md) |
| Translation (M6) | `translation/` | `translation.py` | `TranslationTab` | `test_translation` | [translation](docs/features/translation.md) |
| Learning (M7) | `learning/` | `learning.py` | `pages/LearningPage` | `test_learning` | [learning](docs/features/learning.md) |
| Style model (M8) | `finetune/` (training: top-level `finetune/`) | `finetune.py` | `pages/StyleModelPage`, `StylePanel` | `test_style_model` | [finetune](docs/features/finetune.md) |
| Genres (M9, M9.1) | `genres/` (`data/*.yaml`) | `genres.py` | `SettingsTab` | `test_genres` | [genres](docs/features/genres.md) |
| Context sync, style templates (M10) | `sync/` | `sync.py` | `SyncCard` (on Dashboard), `StyleTab` | `test_sync` | [sync](docs/features/sync.md) |
| Outline, threads, setups (M11) | `outline/` | `outline.py` | `OutlineTab` (cards: `OutlineEditor`, `OutlineDeriveCard`, `OutlineThreadsCard`, `OutlineSetupsCard`; shared: `outlineFields`, `outlineChapters`) | `test_outline` | [outline](docs/features/outline.md) |
| Timeline, character state (M12) | `timeline/` | `timeline.py` | `TimelineTab`, `StateCheckPanel` | `test_timeline` | [timeline](docs/features/timeline.md) |
| Backup and restore (M14) | `backup/` (`archive.py` entry point; `layout.py`, `pack.py`, `unpack.py`; `auto.py`) | `backup.py` | `ImportCard` (on Dashboard), `BackupCard` (project settings) | `test_backup` | [backup](docs/features/backup.md) |
| KDP texts (M15) | `marketing/` | `marketing.py` | `MarketingTab` | `test_marketing` | [marketing](docs/features/marketing.md) |
| Craft review (M17) | `craft/` | `craft.py` | `CraftPanel` | `test_craft` | [craft](docs/features/craft.md) |
| Series (M18) | `series/` | `series.py` | `pages/SeriesPage`, `SeriesCard`, `SeriesPanels`; calls in `src/seriesApi.ts` | `test_series` | [series](docs/features/series.md) |
| Autopilot (M19) | `autopilot/` (`service.py` entry point; `state.py`, `estimate.py`, `loop.py`, `gates.py`, `review.py`) | `autopilot.py` | `AutopilotPanel` | `test_autopilot` | [autopilot](docs/features/autopilot.md) |
| Review auto-fix (M20) | `autofix/` (`service.py` entry point; `locate.py`, `locate_fallback.py`, `propose.py`, `apply.py`, `store.py`) | `autofix.py` | `IssueFixCard` (in `ChapterIssues`); calls in `src/autofixApi.ts` | `test_autofix` | [autofix](docs/features/autofix.md) |
| Costs, budget (M13) | `costs/` (`llm/client.py` records usage) | `costs.py` | `pages/CostsPage`, `CostsTab`, `UsageTable`, `useCosts` | `test_costs` | [costs](docs/features/costs.md) |
| System status, LLM, errors | `llm/`, `config.py`, `errors.py` | `health.py` | `pages/Dashboard`, `ErrorMessage`, `useErrorText` | `test_health`, `test_llm_errors` | |

## Adding a feature

1. **Spec and status:** write `docs/features/<area>.md` and add a row to the milestone table in `docs/ROADMAP.md`.
2. **Models:** Pydantic models in `backend/app/<feature>/models.py`.
3. **Storage:** project data goes into `project.db`. New tables or columns are a new file `backend/app/migrations/project_db/NNNN_<name>.py` with the next free number, defining either `SQL = """..."""` or `def up(conn)`; global data (library, rules, sync, costs) goes into `backend/app/migrations/global_db/` (see `backend/app/migrations/__init__.py`). Never edit, rename or renumber an existing file. If a merge leaves two files with the same number (tests fail with "duplicate migration number"), rename your own file to the next free number.
4. **Service:** logic in `<feature>/service.py`, prompt texts in `backend/app/prompts/de/<feature>.yaml` and `en/<feature>.yaml` (loaded with `load_prompts`), Claude calls via `app.llm.client` (see [backend/CLAUDE.md](backend/CLAUDE.md)).
5. **Errors:** raise `not_found`/`conflict`/`bad_request`/`AppError` from `backend/app/errors.py` with a dotted code, and add the text under `errors.<code>` in the feature's own `frontend/src/i18n/de/<feature>.json` and `en/<feature>.json` (as `"errors": {"<feature>": {...}}` next to its UI section; files are merged recursively), not in the shared `errors.json`.
6. **Router:** `backend/app/api/<feature>.py` exporting `router = APIRouter(prefix="/api/projects/{slug}/<feature>")`. It is registered automatically; do not edit `backend/app/main.py`.
7. **Frontend API:** run `npm run gen:api` in `frontend/`, then put the feature's schema aliases (`export type X = Model<'X'>`) and an `export const <feature>Api = {...}` object of calls into its own `frontend/src/<feature>Api.ts`, using `request`/`json`/`p` from `api.ts` (template: `src/timelineApi.ts`). Components import from that file directly; do not edit `api.ts` for a feature.
8. **UI:** component in `frontend/src/components/`, loading data with `useApiData` and running actions with `useAction` from `src/useApi.ts` (template: `src/components/SeriesCard.tsx`; see "Component pattern" in [frontend/CLAUDE.md](frontend/CLAUDE.md)); a new project tab also needs a `NavLink` and a `Route` in `frontend/src/pages/ProjectPage.tsx`, a new top-level page a route in `frontend/src/App.tsx`.
9. **i18n:** every new key in both `frontend/src/i18n/de/<feature>.json` and `en/<feature>.json` (a new top-level section gets its own file in both folders; that file may also add keys to a shared section such as `errors`, but each key is defined in only one file).
10. **Tests:** `backend/tests/test_<feature>.py` using the `client`/`project` fixtures from `conftest.py` and a fake LLM via `llm.set_llm()`.
11. **Module map:** add the feature to the table above. Run the backend and frontend commands from "Code".
