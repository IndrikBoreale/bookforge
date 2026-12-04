# Jobs and autopilot made visible (M27)

## Goal
Several long processes run in the background and report themselves only as a line of text: the autopilot, beta readers, translation, the auto-fix queue, style retraining, scene plans for many chapters, the whole-book review. M27 shows them as what they are:
- **Autopilot timeline**: the run as a row of nodes (draft or starting text, every round, how it ended) with each round's checks passed, own cost and duration; small charts per quality gate show the value over the rounds against its limit; clicking a round shows what it changed.
- **Unified job display**: one progress component (phases, bar, elapsed time, estimated time left, cancel) used by every long process, plus a job tray in the sidebar that lists what is running across projects.

## Decisions
- Charts are hand-written SVG like `CraftPacingChart`; no chart library.
- A round's own cost (`cost_delta_usd`) is the difference of the running total to the previous round (or to the draft cost before round 1). The running total `cost_usd` is updated after the round's rewrites, so the rewrite cost belongs to the round that made it.
- A round's diff goes from the version it checked (`version`) to the version its rewrites produced (`rewrite_version`); the last round usually has none.
- Old autopilot logs stay readable: the new fields have defaults.
- The job list is a read model over the features' own status: autopilot logs, beta reader, translation and auto-fix batch jobs, the book import and style retraining. Nothing is stored twice; only the durations of finished jobs are kept (global table `job_durations`) for the estimate.
- Batch API jobs move on only when polled. The job list polls them too, at most every 20 seconds per project and kind, and books any cost to the job's project with the feature's own action (`beta_readers`, `translation`, `autofix_propose`). A failing source is logged and left out; the others are still listed.
- Time left: from the progress so far when a job reports some (`elapsed / done * (total - done)`), else the median of the last 20 finished jobs of the kind minus the elapsed time, else none.
- Finished jobs stay in the list for 15 minutes. Batch API jobs cannot be stopped (`cancel_path` is empty); autopilot and retraining point to their existing cancel routes.
- Scene plans for many chapters and the whole-book review run as server jobs (`jobs/runner.py`): a background thread per kind and project, progress per chapter, a stop request checked before each step, costs booked to the project explicitly (a thread starts with an empty usage context). The last job per kind and project is kept in `jobs/<kind>.json` in the project folder and written on every step. After a restart a job still marked running there reads as `interrupted` (route, job list, a hint in the chapters tab and the review section) and is not resumed on its own, so no costs arise unasked; its `finished_at` is when the restart was noticed. The results (scene plans, the report) are stored by the features as before. The old synchronous `POST /book/review` stays for other callers; the UI uses the job.
- Not listed: the style-dataset neutralizing batch (global, short and started by hand on the style model page) and the book import's finished runs (no timestamps are stored).

## API
- `GET /api/jobs` returns `JobList.jobs[]`: `id`, `kind` (`autopilot`, `beta_readers`, `translation`, `autofix`, `retrain`, `book_import`), `project`, `project_title`, `chapter`, `status` (`running`, `done`, `failed`, `cancelled`), `phase`, `done`/`total`, `started_at`, `finished_at`, `eta_seconds`, `cancel_path` (POST) and `link` (frontend route). Running jobs come first.
- Server jobs: `POST /api/projects/{slug}/chapters/planning/beats` (start), `GET` (state, `ServerJob` or null), `POST .../planning/beats/cancel`; the same three under `/api/projects/{slug}/book/review/job` (start takes `{continuity}`). Errors `jobs.already_running`, `jobs.not_running`, `jobs.no_scene_plans`.

## Code map
- Autopilot data: `Round.started_at`, `finished_at`, `cost_delta_usd`, `rewrite_version` and `AutopilotRun.draft_cost_usd` in `autopilot/models.py`; set in `autopilot/loop.py` through `state.close_round`; tests in `test_autopilot.py`.
- Job registry: `backend/app/jobs/` (`models.py`, `sources.py` with one collector per feature, `store.py` for durations, `service.py` with the list and the estimate), route `api/jobs.py`, migration `global_db/202612041800_job_durations.py`, `book_import.service.is_running`; tests `test_jobs.py`.
- Server jobs: `jobs/runner.py` (thread, state on disk, stop), `jobs/server.py` (scene plans, book review), `progress` hook in `book/review.run_review`, `server_jobs` in `jobs/sources.py`; routes in `api/chapters.py` and `api/book.py`; UI in `ChaptersTab` and `BookReviewSection` with `JobProgress`; tests `test_server_jobs.py`.
- Job UI: `frontend/src/jobsApi.ts`; `components/ui/JobProgress.tsx` (optional phase steps, bar with an indeterminate state while nothing is done yet, elapsed time, time left from the server or from done/total, cancel); `components/JobTray.tsx` in the `AppSidebar` footer (hidden without jobs, polls every 5 s while something runs, else every 30 s; the list opens beside the sidebar); used in `BetaRunPanel`, `RetrainCard`, `TranslationTab` and `FixQueue`; texts `ui.job.*`, styles `styles/jobs.css`.
- Autopilot UI: `AutopilotTimeline.tsx`, `AutopilotGateChart.tsx` and `AutopilotRoundDiff.tsx`, shown in `AutopilotPanel.tsx`; texts `autopilot.timeline.*`; styles in `styles/autopilot.css`.

## Slices
Merge strictly in this order.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 0 | Split the autopilot panel | mechanical, no behaviour change | – | claude/m27-0-split-autopilot-panel |
| 1 | Autopilot timeline | this spec, ROADMAP row; round timing, own cost and rewrite version; timeline, gate charts and round diff (~450 LoC; the planned data and UI slices joined because the data slice alone was under 150 lines) | 0 | claude/m27-1-autopilot-timeline |
| 2 | Job registry | `jobs/` package, `GET /api/jobs` collecting autopilot, beta readers, translation, auto-fix, retraining, neutralizing and book import into one `Job` model with an ETA from earlier durations, cancel forwarded to the existing routes (~450 LoC) | 1 | claude/m27-2-job-registry |
| 3 | Job UI | `ui/JobProgress.tsx` and the sidebar `JobTray.tsx`; replaces the status lines in `BetaRunPanel`, `RetrainCard`, `TranslationTab`, `FixQueue` (~400 LoC) | 2 | claude/m27-3-job-ui |
| 4 | Server jobs | scene plans for many chapters and the whole-book review run as background threads with progress per chapter and appear in the registry (~450 LoC) | 3 | claude/m27-4-server-jobs |
