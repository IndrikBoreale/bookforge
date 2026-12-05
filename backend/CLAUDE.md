# Backend conventions (FastAPI, Python 3.12, uv)

Root rules and where code lives: [../CLAUDE.md](../CLAUDE.md). New feature: the `new-feature` skill.

## Commands
- Format, lint, test: `uv run ruff format . && uv run ruff check . && uv run pytest` (run in `backend/`). While working, run a single file: `uv run pytest tests/test_<feature>.py -q`.
- CI runs `uv sync --locked`, `ruff check`, `ruff format --check` and `pytest -q -n auto` (xdist; tests must not share state). Ruff: line length 100, rules `E F I UP B SIM`.

## Module layout
- One package per feature in `app/<feature>/`: `models.py` (Pydantic), `store.py` (persistence), `service.py` (logic, Claude calls), `prompts.py` (loads the feature's texts from `app/prompts/<lang>/<feature>.yaml`). Not every feature has all of them. A large service may be split into sub-modules (e.g. `translation/glossary.py`, `translation/batch.py`); `service.py` stays the entry point and re-exports the public names.
- Routers are thin and live in `app/api/<feature>.py`: validate, call the store/service, return a Pydantic model. `app/main.py` registers the `router` of every module in `app/api/` automatically (sorted by name), so a new feature never edits `main.py`. Helper modules in `app/api/` without a router must start with `_`.
- Cross-feature imports use module aliases: `from app.projects import store as projects`, `from app.chapters import store as chapters`, `from app.llm import client as llm`.
- Settings come from `app/config.py` (`get_settings()`, cached, reads `.env`). The data root is `settings.bookforge_data`.

## Storage
- Project metadata: `data/projects/<slug>/project.yaml` via `app/projects/store.py`. `project_dir(slug)` validates the slug and raises `project.not_found`.
- Per-project SQLite: `project.db` via `app/projects/db.py` `connect(slug)` (context manager; applies pending migrations, commits on exit, `row_factory = sqlite3.Row`).
- Every database has one folder of migration files: `app/migrations/global_db/` (global), `app/migrations/project_db/` (project, incl. outline, timeline and marketing tables), `app/migrations/series_db/` (series). `load_migrations()` in `app/migrations/__init__.py` reads them into `MIGRATIONS` (in `app/db.py`, `app/projects/db.py`, `app/series/db.py`): legacy `NNNN_*.py` files in number order, then `YYYYMMDDHHMM_*.py` files in time order. `migrate()` applies every step not yet recorded in the table `schema_migrations(name, applied_at)` on `connect()`. `PRAGMA user_version` still holds the highest legacy step; databases from before the table get their legacy steps 1..user_version recorded on first contact.
- Global data (library, passages, learned rules, fine-tune jobs, style templates, sync state): `data/global.db` via `app/db.py`.
- Series (M18): `data/series/<slug>/series.yaml` plus `series.db` via `app/series/db.py` `connect(slug)`. Volume-scoped data is keyed by project slug.
- Schema change: step 3 of the `new-feature` skill. New columns use `add_column(conn, table, column, decl)`. Tests for upgrades of old databases: `tests/test_migrations.py`, name tracking: `tests/test_migration_tracking.py`.
- Lists and dicts go into `TEXT` columns as JSON: write with `json.dumps(value, ensure_ascii=False)`, read with `row_to_dict(row, json_fields=(...), bool_fields=(...))` from `app/db.py`. Timestamps are ISO strings from `app/clock.py` `now_iso()`.
- Larger per-chapter results are JSON files in the project folder (e.g. `craft/chapter-<n>.json`, `script_review.json`): write with `app/jsonfile.py` `write_model` (atomic through `<name>.tmp`), read with `read_model(path, Model, default)`.
- New SQLite databases open through `open_sqlite(path, migrations)` from `app/db.py`.

## Errors
- Raise `not_found(code, **params)`, `conflict(...)`, `bad_request(...)` or `AppError(status, code, **params)` from `app/errors.py`. The response is `{"detail": {"code", "params"}}`.
- Codes are dotted, `<area>.<reason>` (e.g. `project.not_found`, `script.unresolved_contradictions`). Every code needs a text under `errors.<code>` in the feature's `frontend/src/i18n/{de,en}/<feature>.json` (generic codes in `errors.json`). `npm run lint` finds literal codes in raise helpers and `"code"`/`"error"` dicts; a code built from a variable or f-string needs a `# i18n-codes: a.b c.d` comment next to it.

## Claude calls (`app/llm/client.py`)
- `llm.complete(system=, prompt=, effort=)` for text, `llm.complete_json(system=, prompt=, schema=, effort=)` for structured output (JSON schema enforced by the API), `llm.stream(...)` for streamed text, `batch_*` for the Batch API (translation).
- Model and effort come from the call-profile table `app/llm/profiles.py`: add a profile and pass `**profiles.kwargs("<profile>")` instead of `model=`/`effort=` literals. Estimators read the model with `profiles.model(...)`, so a table change updates estimates too. Effort is `low`/`medium`/`high`/`xhigh`/`max`.
- `system` is one text or a list of cache blocks; each block gets its own cache marker (at most two, the user `prefix` takes a third). With a `prefix`, the client sends the changing block (learned rules, Bible) after it, so a Bible change keeps the prefix cached. A call that needs the book context passes `app.generation.context.system_blocks(project)` (stable block with script and style first, then learned rules and Bible) and `chapter_context(...)`, ideally as `prefix=`, so the prompt cache applies; own instructions go after the blocks as an extra entry. `system_prompt(project)` is the joined text for estimates; `llm.system_text(system)` joins blocks in tests and fakes.
- API errors are translated to `llm.*` codes in the client; services do not catch them.
- Every call is recorded for cost tracking (M13) and blocked with `costs.budget_exceeded` when the project budget is used up. Project, chapter and action come from the request URL, so new features need nothing extra; use `costs.tracker.usage_context(action=...)` only to refine the action. Batch results with custom IDs `ch-<n>` are booked to chapter n.
- Prompt and label texts live in YAML, one file per feature and language: `app/prompts/<lang>/<feature>.yaml`. Load them once at module level with `T = load_prompts("<feature>")` (or `load_prompts("<feature>", "<section>")` when a file has several sections) from `app.prompts` and use `T[project.language][key]`. Both languages need the same keys and `{placeholders}` (`tests/test_prompts.py`). German prompt texts are book content and stay German. Word lists and regexes for text analysis stay in Python.

## Streaming
- Streamed endpoints return `StreamingResponse(..., media_type="text/event-stream")`. The generator yields `data: <json>\n\n` events with a `type` (`text`, `status`, `done`, `error`). Errors inside the stream are sent as `{"type": "error", "code", "params"}` instead of raising (see `app/generation/pipeline.py`).

## Background tasks
- Work after chapter approval is registered per feature in `app/hooks.py`: decorate a `*_safely(slug, number)` function in the feature module with `@on_chapter_approved` (e.g. `learn_safely`, `track_safely`, `propose_safely`). The approve route runs all hooks in one FastAPI background task; `api/chapters.py` never lists them. The module must be imported by its router so the hook registers.
- A hook skips translation projects and runs its work through `run_safely(task, failure_message, on_error=...)` from `app/llm/tasks.py`, which only logs failures; the registry wraps each hook the same way. Hooks must not depend on each other's order. Failures never affect the approval. Validate list items of a Claude JSON answer with `valid_items(raw, Model)`.
- "Already running" guards use `Busy` from `app/busy.py` (`guard(key, code)`, or `acquire`/`release` across threads). Batch API jobs claim the job row with `app/batch_jobs.py` `claimed(...)` before taking over results, so two polls never apply them twice.

## Tests
- `tests/conftest.py` isolates every test: temporary `BOOKFORGE_DATA`, no API key, unreachable LanguageTool and style model, fake embedder, `llm.reset_llm()`.
- Fixtures: `client` (`TestClient(create_app())`), `project` (creates a fantasy project), `claude` (the chapter tests' fake Claude) and `book` (project with analysed script and one Bible entry); a module may override `claude` or `book` with its own. Sample texts in `tests/fixtures.py`, chapter workflow steps in `tests/workflow.py`.
- Never import from another `test_*.py` file. Code shared by several test files (fake Claudes, fixtures of one area, small builders) lives in `tests/helpers/<area>.py`; a test module takes a shared fixture with `book = backup.book` after `from tests.helpers import backup`.
- Replace Claude with `llm.set_llm(fake)` / `llm.set_stream_llm(fake)`; the fake receives the same keyword arguments (`system`, `prompt`, `schema`, ...).
