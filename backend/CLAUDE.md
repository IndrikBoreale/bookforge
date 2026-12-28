# Backend conventions (FastAPI, Python 3.12, uv)

Details and examples for storage, background work and test fakes: `backend-patterns` skill.

## Commands
- In `backend/`: `uv run ruff format . && uv run ruff check .`; while working one test file: `uv run pytest tests/test_<feature>.py -q`; before a push `scripts/check`. Only CI runs the whole suite, `pytest -q -n auto` (xdist: tests must not share state). Ruff: line length 100, rules `E F I UP B SIM`; a hook formats edited `backend/**/*.py`.

## Module layout
- One package per feature in `app/<feature>/`: `models.py` (Pydantic), `store.py` (persistence), `service.py` (logic, Claude calls; may be split, `service.py` re-exports the public names), `prompts.py` when needed.
- Routers are thin, in `app/api/<feature>.py`, and register themselves (`main.py` loads every module in `app/api/`; helper modules there start with `_`).
- Cross-feature imports use module aliases: `from app.projects import store as projects`, `from app.chapters import store as chapters`, `from app.llm import client as llm`.
- Settings: `app/config.py` `get_settings()` (cached, reads `.env`); data root `settings.bookforge_data`.

## Storage
- Project data via `app/projects/store.py` and `app/projects/db.py` `connect(slug)`; global data `app/db.py`; series `app/series/db.py`.
- Migrations: a new step is a new file `app/migrations/<db>_db/YYYYMMDDHHMM_<name>.py` (current UTC). Never edit, rename or delete an existing file, never add `NNNN_` files.
- A new table in `project.db`, or a column with chapter numbers or Story Bible entry IDs, is declared in `app/story_data.py`; `tests/test_story_data.py` checks it.
- Tables go through `Table` from `app/table.py`, JSON columns through `row_to_dict`, per-chapter JSON files through `app/jsonfile.py` (`write_model`, `read_model`, `JsonDoc`); joins and bulk statements stay raw SQL. Timestamps: `app/clock.py` `now_iso()`.

## Errors
- Raise `not_found`/`conflict`/`bad_request`/`AppError(status, code, **params)` from `app/errors.py`; the response is `{"detail": {"code", "params"}}`. Codes are dotted `<area>.<reason>`; their texts live in the frontend i18n (frontend side rules). A code built from a variable needs a `# i18n-codes: a.b c.d` comment so lint finds it.
- New or changed `except Exception` logs with context, re-raises or says in a comment why not.

## Claude calls (`app/llm/client.py`)
- `llm.complete` (text), `llm.complete_json(schema=...)`, `llm.stream`, `batch_*` (Batch API). API errors and incomplete or empty answers (`llm.too_long`, `llm.refused`, `llm.empty`) become `llm.*` codes in the client; services do not catch them. A structured answer that cannot be parsed or does not fit the answer model is asked again once on the next stronger model.
- Model and effort come from call profiles: declare them in the feature's own `app/<feature>/call_profiles.py` (`PROFILES = {"<profile>": Profile(role, effort)}`, collected by `app/llm/profiles.py`) and pass `**profiles.kwargs("<profile>")`, never `model=`/`effort=` literals: the usage row gets its profile from there too. `data/ai-profiles.json` may override a profile. Estimators use `profiles.model(...)`.
- `system` is a text or a list of cache blocks (at most two markers, a `prefix` takes a third). Calls that need the book context pass `app.generation.context.system_blocks(project)` and `chapter_context(...)`, ideally as `prefix=`, so the prompt cache applies; own instructions go after them. `system_prompt(project)` is the joined text for estimates.
- Every call is recorded for costs and blocked by `costs.budget_exceeded`; project, chapter and action come from the request URL. Use `costs.tracker.usage_context(action=...)` only to refine the action. Batch custom IDs `ch-<n>` book to chapter n.
- Prompts: `app/prompts/<lang>/<feature>.yaml`, loaded once with `T = load_prompts("<feature>")`, used as `T[project.language][key]`. Both languages need the same keys and placeholders (`tests/test_prompts.py`). German prompts stay German. Word lists and regexes stay in Python.
- Structured answers: `complete_model(Model, profile=, system=, prompt=, **kw)` and Batch API results `batch_result(outcome, Model)` from `app/llm/typed.py` (schema, profile and lenient validation built in). Prefer them to `complete_json` plus `.get(...)`/`valid_items(...)` by hand.

## Streaming
- `EventStream(generator)` from `app/api/_stream.py`, never a bare `StreamingResponse`: it closes the generator when the client goes away, so its `finally` blocks run at once. The generator yields `data: <json>\n\n` events with `type` `text`/`status`/`done`/`error`; errors in the stream are `{"type": "error", "code", "params"}` (see `app/generation/passage.py`).
- A chapter text is written in a background job that pages only follow (`app/generation/writing.py`: start, `join`, `cancel`).
- `llm.stream` yields an empty piece while Claude is silent (`app/llm/reading.py`): pass it on as `ALIVE`, never skip it silently, or a cancel is noticed only with the next text. To cancel, close the generator from the thread that reads it.

## Background work
- After chapter approval: `@on_chapter_approved` from `app/hooks.py`; per-chapter cleanup on delete: `@on_chapter_deleted`. Hooks never affect the approval and must not depend on each other's order.
- Threads start only through `app/jobs/threads.py` `threads.spawn(work, name=...)`. A long-running job registers with `register_kind` (`app/jobs/registry.py`), Batch API jobs use `BatchJob` (`app/batch_jobs.py`), cost estimates `register_estimator`; every cost action needs a `costs.actions.<action>` label and every job kind a `ui.job.kind.<kind>` label, both in the feature's own i18n file. "Already running" guards: `Busy` from `app/busy.py`.

## Tests
- `tests/conftest.py` isolates every test (temporary data, no API key, fakes; requests to the unreachable LanguageTool and style models fail at once). Fixtures: `client`, `project`, `claude`, `book`.
- Replace Claude with `FakeLLM(...).install()` / `FakeBatch(...).install()` from `tests/helpers/llm.py`; hand-written fakes only for what they do not cover. `FakeSdk` (`tests/helpers/claude_sdk.py`) replaces only the SDK, for tests of the exact request or a stop reason.
- Never import from another `test_*.py`; shared fakes and fixtures go into `tests/helpers/<area>.py`.
