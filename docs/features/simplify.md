# Simplify: less boilerplate per feature

Goal: the same features with less code to copy per feature, fewer central lists to edit and fewer always-loaded rule tokens. No user-visible change.

## Findings that drive the slices
- **Rules:** about 30 KB of `CLAUDE.md` files loaded per session, with several rules written four or five times. Slice 1 halves it.
- **Store layer:** no shared CRUD helper. There are 13 copies of get-or-404, 18 hand-built partial `UPDATE`s and about 22 one-line row mappers.
- **Claude calls:** `llm.complete_json` returns a raw dict although every caller has a Pydantic model. This leads to 33 `.get("x", [])` calls, hand-written type checks, and batch results parsed by hand in four places.
- **Background jobs:** five separate mechanisms and three copies of the thread `spawn`. `jobs/sources.py` (287 lines) is mostly adapters. A new job kind touches `JobKind`, the sources, the cost action map, the estimate `if`/`elif` chain and the labels, and these lists already drift: there are no cost labels for `autofix_propose`, `beta_readers`, `craft` or `marketing`.
- **Chapter delete:** `delete_chapter` leaves `chapter_questions`, `craft/chapter-N.json` and the autopilot log behind, so a new chapter with the same number inherits them.
- **Frontend:**
  - About 9 components copy the cost → start → poll → reload job cycle, with different status checks and poll intervals.
  - `OutlineThreadsCard`/`OutlineSetupsCard` and `BibleTab`/`SeriesBible` are near-duplicates.
  - The chapter view has 8 "save if dirty" variants with different guards and wires every panel by hand.

## Slices
Slices 2, 3 and 4 touch separate files and may run in parallel from `main`, as approved by the owner. Slice 5 starts after 2–4 are merged. The last slice deletes this section.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Rules and tooling | CLAUDE.md files slimmed, `docs/features/index.md`, finished Slices sections removed, skills fixed, `check.py` docs fast path, `scripts/followup.py` (0 LoC) | – | claude/simplify-1-rules-tooling |
| 2 | Backend helpers | `app/table.py` (`Table`, `JsonDoc`), `complete_model`/`batch_result`, shared `FakeLLM`/`FakeBatch`; outline, bible, clarify, craft, script review converted (~700 LoC) | – | claude/simplify-2-backend-helpers |
| 3 | Job registry | `register_kind` drives `JobKind`, sources, links, cancel and labels; one `spawn`; `BatchJob` helper; estimator registry; consistency test; `on_chapter_deleted` hook cleaning clarify, craft and autopilot data (~700 LoC) | – | claude/simplify-3-job-registry |
| 4 | Frontend helpers | `useJob`, `useCrudList` + `EditableList`, `ChapterContext` with one `ensureSaved` and a panel list (~800 LoC) | – | claude/simplify-4-frontend-helpers |
| 5 | Mechanical migration | remaining stores on `Table`, `post()`/`del()` everywhere, generic i18n keys to `common.*`, review prompts out of `generation.yaml`, `new-feature` skill on the new helpers; no behaviour change | 2, 3, 4 | claude/simplify-5-migrate |

### Slice details
- **2:**
  - `Table(name, model, json_fields, bool_fields, not_found_code)` with `get`/`list`/`insert`/`update`/`delete` on `db.row_to_dict` and `now_iso`.
  - `JsonDoc(path_fn, model, default)` on `jsonfile`.
  - `complete_model(Model, *, profile, system, prompt)` builds `strict_schema(Model)`, applies the profile and `usage_context(action=profile)`, validates leniently and raises `llm.invalid_json`.
  - `batch_result(outcome, Model)` replaces the parsers in `autofix/queue.py`, `beta_readers/reading.py`, `translation/batch.py` and `finetune/dataset.py`.
  - `tests/helpers/llm.py` provides a scriptable `FakeLLM` (falls back to `app/llm/fake.py`) and one `FakeBatch`.
- **3:**
  - `jobs/registry.py` with `register_kind(kind, collect, link, cancel)`.
  - A single `spawn` seam replaces the copies in `jobs/runner.py`, `autopilot/service.py` and `beta_readers/jobs.py`.
  - A `BatchJob` helper covers the `latest_job`/`claimed`/`poll` cycle of translation, auto-fix and beta readers.
  - `costs/estimate.py` dispatches through a dict instead of the `if`/`elif` chain.
  - `test_jobs_registry.py` fails when a kind lacks a `ui.json` `jobs.kind` label or a `costs.json` action label. Add the missing labels.
  - Job URLs stay as they are.
  - The `on_chapter_deleted` hook in `hooks.py` comes with a test that deletes a chapter, recreates it and finds no old data.
- **4:**
  - `useJob({ load, isRunning, ms, onFinished, costAction })` replaces the job cycle in BetaRunPanel, TranslationTab, FixQueue, BookReviewSection, ChaptersTab, RetrainCard, AutopilotPanel, SeriesImportForm, StyleModelPage and LibraryPage. JobTray uses its normal polling.
  - `useCrudList` + `<EditableList>` replace the duplicated list logic in the outline cards, then BibleTab and SeriesBible.
  - A `ChapterContext` gives one `ensureSaved()` and a panel list `{ id, titleKey, when, render }`, so a new chapter panel no longer edits `ChapterView.tsx`.
  - Covered by `npm run e2e`.
