---
name: new-feature
description: Step-by-step checklist for adding a new BookForge feature or milestone end to end (spec, models, migration, service, prompts, errors, router, frontend API, UI, i18n, tests). Use when creating a new feature package, a new API router, a new project tab or page, or a new database table or column.
---

# Adding a feature

Paths follow the convention in `docs/features/index.md`; details of each step are in the side rules (`backend/CLAUDE.md`, `frontend/CLAUDE.md`), not repeated here. Work that needs several PRs: `multi-pr` skill first.

1. **Spec:** `docs/features/<area>.md`. A milestone also gets a file in `docs/roadmap/` when it starts; the PR that completes it sets `done`. In the PR that makes it usable: a user guide section in `docs/guide/` (What it does, Where to find it, How to use it, Example, Tips and limits; it links the spec) and an entry in the `readme:` HTML comment above the title of that page; the next release writes it into the README, so do not edit that list.
2. **Models:** `backend/app/<feature>/models.py`.
3. **Storage:** a new migration file `YYYYMMDDHHMM_<name>.py` in the right `app/migrations/<db>_db/` folder (backend rules, Storage); read and write the table through a `Table` from `app/table.py`, a per-project JSON file through `JsonDoc`.
4. **Service and prompts:** `<feature>/service.py`; prompt YAML in `app/prompts/de/` and `en/`; Claude calls with a call profile in the feature's `app/<feature>/call_profiles.py` (collected by `app/llm/profiles.py`), structured answers through `complete_model` and Batch API results through `batch_result` (`app/llm/typed.py`). A long-running job registers itself with `register_kind` (`app/jobs/registry.py`) plus its name in `JobKind`, its cost estimate with `register_estimator`.
5. **Errors:** dotted codes from `app/errors.py`, texts under `errors.<feature>` in the feature's own i18n file.
6. **Router:** `backend/app/api/<feature>.py` with `router = APIRouter(prefix=...)`; registers itself.
7. **Frontend API:** `frontend/src/<feature>Api.ts` (template `src/timelineApi.ts`); run `npm run gen:api` after backend changes.
8. **UI:** a component using `useApiData`/`useAction` (template `src/components/SeriesCard.tsx`); a background job with `useJob` and its `isRunning` in `<feature>Api.ts`; a list edited inline with `useCrudList` and `<EditableList>`; a chapter panel is one file `components/chapterPanels/<id>.tsx` exporting `panel` (with `order`). A tab exports `tab: ProjectTab` (with `area` and `icon`), a page exports `page: Page`; both register themselves.
9. **i18n:** keys in both `src/i18n/de/<feature>.json` and `en/<feature>.json`, including the feature's `costs.actions.<action>` and `ui.job.kind.<kind>` labels (files merge recursively).
10. **Tests:** `backend/tests/test_<feature>.py` with the `client`/`project` fixtures and `FakeLLM`/`FakeBatch` from `tests/helpers/llm.py`; a Claude-backed UI flow also gets an offline spec in `frontend/e2e/`.
11. **Index:** only if the feature breaks the naming convention, add a row to `docs/features/index.md`.
12. **Before it is done:** go through [failure-modes.md](failure-modes.md), then `scripts/check`.
