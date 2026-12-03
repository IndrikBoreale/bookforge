---
name: new-feature
description: Step-by-step checklist for adding a new BookForge feature or milestone end to end (spec, models, migration, service, prompts, errors, router, frontend API, UI, i18n, tests). Use when creating a new feature package, a new API router, a new project tab or page, or a new database table or column.
---

# Adding a feature

Paths follow the naming convention in the root `CLAUDE.md` ("Where code lives").

1. **Spec and status:** write `docs/features/<area>.md` and add a row to the milestone table in `docs/ROADMAP.md` (only when the milestone starts; no status updates per PR). The PR that makes the milestone complete sets its row to `done` (merging is the acceptance; never write "in review"). Add or update the feature's entry in the README "Features" list (bold name plus a 1-2 sentence explanation) in the PR that makes it usable. Work that needs several PRs: use the `multi-pr` skill first.
2. **Models:** Pydantic models in `backend/app/<feature>/models.py`.
3. **Storage:** project data goes into `project.db`. New tables or columns are a new file `backend/app/migrations/project_db/YYYYMMDDHHMM_<name>.py` (current UTC time, e.g. `202612021530_scene_notes.py`), defining either `SQL = """..."""` or `def up(conn)`; global data (library, rules, sync, costs) goes into `backend/app/migrations/global_db/` (see `backend/app/migrations/__init__.py`). Applied steps are tracked by name, so parallel branches never clash; do not add new `NNNN_` files. Never edit, rename or delete an existing file.
4. **Service:** logic in `<feature>/service.py`, prompt texts in `backend/app/prompts/de/<feature>.yaml` and `en/<feature>.yaml` (loaded with `load_prompts`), Claude calls via `app.llm.client` (see `backend/CLAUDE.md`).
5. **Errors:** raise `not_found`/`conflict`/`bad_request`/`AppError` from `backend/app/errors.py` with a dotted code, and add the text under `errors.<code>` in the feature's own `frontend/src/i18n/de/<feature>.json` and `en/<feature>.json` (as `"errors": {"<feature>": {...}}` next to its UI section; files are merged recursively), not in the shared `errors.json`.
6. **Router:** `backend/app/api/<feature>.py` exporting `router = APIRouter(prefix="/api/projects/{slug}/<feature>")`. It is registered automatically; do not edit `backend/app/main.py`.
7. **Frontend API:** the types in `src/api.gen.ts` regenerate automatically on `npm run dev`/`build` (the file is not committed); after backend changes during dev run `npm run gen:api` in `frontend/`. Then put the feature's schema aliases (`export type X = Model<'X'>`) and an `export const <feature>Api = {...}` object of calls into its own `frontend/src/<feature>Api.ts`, using `request`/`json`/`p` from `api.ts` (template: `src/timelineApi.ts`). Components import from that file directly; do not edit `api.ts` for a feature.
8. **UI:** component in `frontend/src/components/`, loading data with `useApiData` and running actions with `useAction` from `src/useApi.ts` (template: `src/components/SeriesCard.tsx`; see "Component pattern" in `frontend/CLAUDE.md`). A new project tab is a `components/<Name>Tab.tsx` that also exports `export const tab: ProjectTab = { path, labelKey, order, visible?, render }` (type in `src/projectTab.ts`; `ProjectPage.tsx` picks it up, do not edit it), a new top-level page a route in `frontend/src/App.tsx`.
9. **i18n:** every new key in both `frontend/src/i18n/de/<feature>.json` and `en/<feature>.json` (a new top-level section gets its own file in both folders; that file may also add keys to a shared section such as `errors`, but each key is defined in only one file).
10. **Tests:** `backend/tests/test_<feature>.py` using the `client`/`project` fixtures from `conftest.py` and a fake LLM via `llm.set_llm()`.
11. **Module map:** only if the feature breaks the naming convention, add a row to the exceptions table in the root `CLAUDE.md`. Then run the backend and frontend commands from "Code".
