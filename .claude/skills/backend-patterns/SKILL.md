---
name: backend-patterns
description: Details and examples of BookForge backend patterns that backend/CLAUDE.md only names - storage paths, migrations, Table and JsonDoc, structured Claude answers, chapter hooks, threads, the job registry and the test fakes. Use when adding a migration, table, column or per-chapter JSON file, a background job or chapter hook, a structured Claude call, or a test that fakes Claude.
---

# Backend patterns

The rules are in `backend/CLAUDE.md`; this is the detail behind them.

## Storage
- Project: `data/projects/<slug>/project.yaml` (`app/projects/store.py`; `project_dir(slug)` raises `project.not_found`) and `project.db` via `app/projects/db.py` `connect(slug)` (applies pending migrations, commits on exit, `sqlite3.Row`). Global data (library, rules, fine-tune, templates, sync, costs): `data/global.db` via `app/db.py`. Series: `data/series/<slug>/` via `app/series/db.py`. New databases open through `open_sqlite(path, migrations)`.
- Migrations: one folder per database (`app/migrations/{global_db,project_db,series_db}/`). A step file holds `SQL = """..."""` or `def up(conn)`; new columns use `add_column(conn, table, column, decl)`. Steps are tracked by name in `schema_migrations`, so parallel branches never clash and slices may merge in any order; a step runs once per database even if a newer file was merged first. Tests: `test_migrations.py`, `test_migration_tracking.py`.
- Never run an unmerged migration against your real `data/` projects: it stays recorded as applied, and if the file changes before merging, the database never sees the final version. Use test data.
- Lists and dicts go into `TEXT` columns as JSON (`json.dumps(value, ensure_ascii=False)`), read with `row_to_dict(row, json_fields=..., bool_fields=...)` from `app/db.py`.
- `Table`: `items = Table("items", Item, json_fields=..., bool_fields=..., not_found_code="area.item_not_found")`, then `get(slug, id)` (404), `list(slug, "chapter = ?", (n,), order=...)`, `insert(slug, values)`, `update(slug, id, changes)` (partial; both return the model and stamp `created_at`/`updated_at`), `delete(slug, id)`. An open connection instead of the slug shares one transaction; `connect=` picks another database. Examples: `outline/store.py`, `bible/store.py`, `clarify/store.py`.
- Any file that is replaced while the app runs goes through `app/jsonfile.py`: `write_text` (`newline="\n"` for fixed line ends), `write_bytes`, `read_text`, `read_bytes`, `copy`; never `Path.write_text`. An interrupted write keeps the old file, and a lock of Windows is waited for. An unreadable file is not a missing one: catch `FileNotFoundError`, not `OSError`. Test fakes for both: `tests/helpers/files.py`.
- Larger per-chapter results are JSON files in the project folder: `write_model` (atomic), `read_model(path, Model, default)`; one file per key through `JsonDoc(path_fn, Model, default)` (`load(slug)`, `save(slug, model)`; example `script_review/service.py`).

## Claude calls
- Prompts with sections: `load_prompts("<feature>", "<section>")`.
- `complete_model(Model, profile=, system=, prompt=, **kw)` builds `strict_schema(Model)` (or takes `schema=`), applies the profile, books the call to the profile when no action is set and validates leniently: invalid list items dropped, missing lists `[]`, missing texts `""`, else `llm.invalid_json`.
- Storing an answer about one chapter: `text = reading.read(slug, n)` before the call, then `with reading.storing(slug, text) as conn:` (`app/chapters/reading.py`); it refuses if the chapter was reopened, changed or deleted meanwhile. Check and write in one transaction elsewhere: `writing(slug)` from `app/projects/db.py`.
- `batch_result(outcome, Model)`: `dict` for the raw object, no model for text.

## Background work
- Approval hook: decorate a `*_safely(slug, number)` function with `@on_chapter_approved`; its module must be imported by its router. Hooks skip translation projects and run through `run_safely(...)` from `app/llm/tasks.py`.
- Delete hook: a cleanup `(slug, number)` decorated with `@on_chapter_deleted` removes per-chapter rows and `chapter-N.json` files. `@on_approved_chapter_deleted` runs only if the chapter had been approved, to take back what approval hooks recorded elsewhere (`outline/tracking.py`).
- Job list: `register_kind(kind, collect, link, cancel)` in the job's own module, plus its name in `JobKind` and a `ui.job.kind.<kind>` label in the feature's own i18n file (files merge recursively, like `costs.actions.<action>`). `BatchJob`: `latest`, `insert`, `update`, `close`, `poll` with the row claim and a `give_up` for a batch the API has lost, `starting` around everything from the first check to the stored job (one start at a time), `resume` before a new batch is paid. `tests/test_batch_jobs_common.py` runs the same tests over every feature that uses `llm.batch_poll`. `tests/test_jobs_registry.py` checks kinds, estimators and `costs.actions` labels.

- Claude task that waits for its turn (M35): `register_task(kind, run, link, check)` from `app/jobs/queue/tasks.py`, the route calls `queue.add(kind, slug)`; the kind also needs its `JobKind` and label. In tests the queue's thread runs inline (`tests/helpers/queue.py`).

## Tests
- `conftest.py`: temporary `BOOKFORGE_DATA`, no API key, unreachable LanguageTool and style model, fake embedder, `llm.reset_llm()`. Fixtures: `client`, `project`, `claude` (chapter fake), `book` (analysed script plus one Bible entry). Samples in `tests/fixtures.py`, chapter workflow steps in `tests/workflow.py`. Threads: `tests/helpers/threads.py` (`run_inline`, `hold`).
- `llm.set_llm(fake)` / `llm.set_stream_llm(fake)`: the fake gets the same keyword arguments. `FakeLLM({key: answer}, fallback=, strict=)`: key is an answer model, schema property name or prompt text; unscripted calls get valid JSON for their schema from `app/llm/fake.py`; records `calls`. `FakeBatch(answer, pending=, usage=)`.
