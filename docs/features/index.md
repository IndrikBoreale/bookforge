# Where code lives

Read this when you need to find a feature's code. Add a row only when a new feature breaks the convention. How authors use each feature: [user guide](../guide/index.md).

A feature `<f>` follows this convention; look there first:
`backend/app/<f>/` (`models.py`, `store.py`, `service.py`), router `backend/app/api/<f>.py`, tests `backend/tests/test_<f>.py`, prompts `backend/app/prompts/<lang>/<f>.yaml`, frontend calls `frontend/src/<f>Api.ts`, UI `frontend/src/components/<F>Tab.tsx` (or `*Panel`, `*Card`, `pages/<F>Page.tsx`), texts `frontend/src/i18n/{de,en}/<f>.json`, spec `<f>.md`.

Only features that break the convention are listed. A spec's "Code map" section lists a feature's further modules; keep module lists there, not here.

| Feature | Deviation |
|---|---|
| Projects, script upload, cover | `projects/` (cover: `covers.py`, router `api/covers.py`, UI `CoverCard`, `BookCover`), `ingest/`; UI `pages/ProjectPage`, `ScriptTab`, `SettingsTab`; tests `test_projects`, `test_covers`, `test_script`, `test_ingest` |
| Story Bible | routes in `api/projects.py` (`/bible`); UI `BibleTab` |
| Script review | UI `ScriptReviewPanel`, `ScriptGateHint`; spec `script-review.md` |
| Library, style profile (M2) | `library/`, `style/`, `text/`; UI `pages/LibraryPage`, `StyleTab`, `MetricsView` |
| Chapters (M3, M16) | `chapters/` + `generation/`; UI `ChaptersTab`, `ChapterView` and `Chapter*` sections, `DiffView`, `PassageRewrite`; tests also `test_passage` |
| Checks (M4) | routes in `api/chapters.py` (`/check`), `api/projects.py` (`/dictionary`, `/ignored-issues`); UI `CheckPanel` |
| Book review, export (M5) | `book/`, `export/`; UI `BookTab` (`BookReviewSection`), `BookInfoTab` (`BookInfoCard` with `useBookInfoForm`), `ExportTab` (`ExportCard`); spec `export.md` |
| Style model (M8) | `finetune/` (training: top-level `finetune/`); UI `pages/StyleModelPage`, `StylePanel`; tests `test_style_model` |
| Genres (M9) | data in `genres/data/*.yaml`; UI `SettingsTab` |
| Sync (M10) | UI `SyncCard` (`pages/SettingsPage`), `StyleTab` |
| Backup (M14) | `backup/archive.py` entry point; UI `ImportCard` (home page, "New"), `BackupCard`, `BackupNote` (every project page) |
| Marketing (M15) | UI `MarketingTab` |
| Craft (M17), Autopilot (M19) | UI `CraftPanel`, `AutopilotPanel` |
| Auto-fix (M20) | UI in the chapter view (`IssueFixCard` in `ChapterIssues`, `StateCheckPanel`) and `FixQueue` in `BookTab`; code map in `autofix.md` |
| Beta readers (M21) | package and texts `beta_readers`/`betaReaders`, errors `beta.*`; code map in `beta-readers.md` |
| Retraining (M22) | scheduler started from `lifespan` in `main.py`, settings in `data/style_retrain.json`; UI on `pages/StyleModelPage`; code map in `retrain.md` |
| Writing insight (M25) | `generation/insight.py`, route in `api/chapters.py` (`/context`); code map in `writing-insight.md` |
| Story overview (M29) | scene plan in `generation/scenes.py` (stored in `beats`); UI `SceneBoard` in `ChapterMeta`, texts `storyOverview.json`; code map in `story-overview.md` |
| Book import (series) | routes under `/api/series/{slug}/volumes/import` and `/api/projects/{slug}/import`; UI `SeriesImportForm` on `pages/SeriesPage`, texts `bookImport.json`; spec and code map in `series.md` |
| Costs (M13) | usage recorded in `llm/usage.py` (context in `costs/context.py`); UI `pages/CostsPage`, `CostsTab`, `UsageTable`, `useCosts` |
| System, LLM, errors | `llm/`, `config.py`, `errors.py`; router `health.py`; UI `ErrorMessage`, `useErrorText`; tests `test_health`, `test_llm_errors` |
