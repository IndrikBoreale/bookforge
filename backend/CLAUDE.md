# Backend conventions (FastAPI, Python 3.12, uv)

## Commands
- In `backend/`: `uv run ruff format . && uv run ruff check . && uv run pytest`; while working one file: `uv run pytest tests/test_<feature>.py -q`. CI runs `pytest -q -n auto` (xdist: tests must not share state). Ruff: line length 100, rules `E F I UP B SIM`.

## Module layout
- One package per feature in `app/<feature>/`: `models.py` (Pydantic), `store.py` (persistence), `service.py` (logic, Claude calls; may be split into sub-modules, `service.py` re-exports the public names), `prompts.py` when needed.
- Routers are thin, in `app/api/<feature>.py`, and register themselves (`main.py` loads every module in `app/api/`; helper modules there start with `_`).
- Cross-feature imports use module aliases: `from app.projects import store as projects`, `from app.chapters import store as chapters`, `from app.llm import client as llm`.
- Settings: `app/config.py` `get_settings()` (cached, reads `.env`); data root `settings.bookforge_data`.

## Storage
- Project: `data/projects/<slug>/project.yaml` (`app/projects/store.py`; `project_dir(slug)` raises `project.not_found`) and `project.db` via `app/projects/db.py` `connect(slug)` (applies pending migrations, commits on exit, `sqlite3.Row`). Global data (library, rules, fine-tune, templates, sync, costs): `data/global.db` via `app/db.py`. Series: `data/series/<slug>/` via `app/series/db.py`. New databases open through `open_sqlite(path, migrations)`.
- Migrations: one folder per database (`app/migrations/{global_db,project_db,series_db}/`). A new step is a new file `YYYYMMDDHHMM_<name>.py` (current UTC) with `SQL = """..."""` or `def up(conn)`; new columns use `add_column(conn, table, column, decl)`. Steps are tracked by name in `schema_migrations`, so parallel branches never clash. Never edit, rename or delete an existing file, never add `NNNN_` files. Tests: `test_migrations.py`, `test_migration_tracking.py`.
- Lists and dicts go into `TEXT` columns as JSON (`json.dumps(value, ensure_ascii=False)`), read with `row_to_dict(row, json_fields=..., bool_fields=...)` from `app/db.py`. Timestamps: `app/clock.py` `now_iso()`.
- Tables go through `app/table.py`: `items = Table("items", Item, json_fields=..., bool_fields=..., not_found_code="area.item_not_found")`, then `get(slug, id)` (404), `list(slug, "chapter = ?", (n,), order=...)`, `insert(slug, values)`, `update(slug, id, changes)` (partial; both return the model and stamp `created_at`/`updated_at`), `delete(slug, id)`. An open connection instead of the slug shares one transaction; `connect=` picks another database. Joins and bulk statements stay raw SQL. Examples: `outline/store.py`, `bible/store.py`, `clarify/store.py`.
- Larger per-chapter results are JSON files in the project folder, written with `app/jsonfile.py` `write_model` (atomic) and read with `read_model(path, Model, default)`; one file per key through `JsonDoc(path_fn, Model, default)` (`load(slug)`, `save(slug, model)`; example `script_review/service.py`).

## Errors
- Raise `not_found`/`conflict`/`bad_request`/`AppError(status, code, **params)` from `app/errors.py`; the response is `{"detail": {"code", "params"}}`. Codes are dotted `<area>.<reason>`; their texts live in the frontend i18n (frontend side rules). A code built from a variable needs a `# i18n-codes: a.b c.d` comment so lint finds it.

## Claude calls (`app/llm/client.py`)
- `llm.complete` (text), `llm.complete_json(schema=...)` (structured, schema enforced by the API), `llm.stream`, `batch_*` (Batch API). API errors become `llm.*` codes in the client; services do not catch them.
- Model and effort come from call profiles: declare them in the feature's own `app/<feature>/call_profiles.py` (`PROFILES = {"<profile>": Profile(role, effort)}`, collected by `app/llm/profiles.py`) and pass `**profiles.kwargs("<profile>")`, never `model=`/`effort=` literals. Estimators use `profiles.model(...)`.
- `system` is a text or a list of cache blocks (at most two markers, a `prefix` takes a third). Calls that need the book context pass `app.generation.context.system_blocks(project)` and `chapter_context(...)`, ideally as `prefix=`, so the prompt cache applies; own instructions go after them. `system_prompt(project)` is the joined text for estimates.
- Every call is recorded for costs and blocked by `costs.budget_exceeded`; project, chapter and action come from the request URL. Use `costs.tracker.usage_context(action=...)` only to refine the action. Batch custom IDs `ch-<n>` book to chapter n.
- Prompts: `app/prompts/<lang>/<feature>.yaml`, loaded once with `T = load_prompts("<feature>")` (or `("<feature>", "<section>")`), used as `T[project.language][key]`. Both languages need the same keys and placeholders (`tests/test_prompts.py`). German prompts stay German. Word lists and regexes stay in Python.
- Structured answers: `complete_model(Model, profile=, system=, prompt=, **kw)` from `app/llm/typed.py` builds `strict_schema(Model)` (or takes `schema=`), applies the profile, books the call to the profile when no action is set and validates leniently (invalid list items dropped, missing lists `[]`, missing texts `""`, else `llm.invalid_json`). Batch API results: `batch_result(outcome, Model)` (`dict` for the raw object, no model for text). Prefer them to `complete_json` plus `.get(...)`/`valid_items(raw, Model)` by hand.

## Streaming
- `StreamingResponse(..., media_type="text/event-stream")` yielding `data: <json>\n\n` events with `type` `text`/`status`/`done`/`error`; errors inside the stream are sent as `{"type": "error", "code", "params"}` (see `app/generation/pipeline.py`).

## Background work
- After chapter approval: decorate a `*_safely(slug, number)` function with `@on_chapter_approved` from `app/hooks.py` (its module must be imported by its router). Hooks skip translation projects, run through `run_safely(...)` from `app/llm/tasks.py`, must not depend on each other's order and never affect the approval.
- Per-chapter data (rows, `chapter-N.json` files) is removed on delete: decorate a cleanup `(slug, number)` with `@on_chapter_deleted` from `app/hooks.py`.
- Threads start only through `app/jobs/threads.py` `threads.spawn(work, name=...)`; tests use `tests/helpers/threads.py` (`run_inline`, `hold`).
- Job list: a long-running kind registers itself with `register_kind(kind, collect, link, cancel)` from `app/jobs/registry.py` in its own module, plus its name in `JobKind` and a `ui.job.kind.<kind>` label in the feature's own i18n file. Batch API jobs use `BatchJob` from `app/batch_jobs.py` (`latest`, `insert`, `update`, `close`, `poll` with the row claim). Cost estimates: `register_estimator(action, fn)` in `app/costs/estimate.py`. Every cost action needs a `costs.actions.<action>` label, also in the feature's own i18n file (files merge recursively). `tests/test_jobs_registry.py` checks all of these.
- "Already running" guards: `Busy` from `app/busy.py`.

## Tests
- `tests/conftest.py` isolates every test (temporary `BOOKFORGE_DATA`, no API key, unreachable LanguageTool and style model, fake embedder, `llm.reset_llm()`). Fixtures: `client`, `project`, `claude` (chapter fake), `book` (analysed script plus one Bible entry). Samples in `tests/fixtures.py`, chapter workflow steps in `tests/workflow.py`.
- Replace Claude with `llm.set_llm(fake)` / `llm.set_stream_llm(fake)`; the fake gets the same keyword arguments. Use `FakeLLM({key: answer}, fallback=, strict=).install()` from `tests/helpers/llm.py` (key: answer model, schema property name or prompt text; unscripted calls get valid JSON for their schema from `app/llm/fake.py`; records `calls`) and `FakeBatch(answer, pending=, usage=).install()`; hand-written fakes only for what they do not cover.
- Never import from another `test_*.py`; shared fakes and fixtures go into `tests/helpers/<area>.py`.
