# Queue for Claude tasks (M35)

## Goal
The author starts Claude tasks in several books, goes on working, and BookForge works through them one after the other. The job tray of [M27](jobs.md) also shows what waits, and its order can be changed.

## Decisions
- One queue across all books. A task runs at once if nothing is before it.
- A task that only waits for a batch at Anthropic does not hold up the next one (slice 2).
- **Restart**: what ran reads as `interrupted` and is not repeated; what waits is held (`held: "restart"`) until the author continues, so no costs arise unasked.
- **Errors**: a failed task shows its reason and the next one runs. An error that would hit every task (no or invalid key, no permission, no credits, no connection) holds the rest (`held: "<code>"`). Failed and interrupted entries stay on the list until the author dismisses them or starts the task again; the others go after 15 minutes.
- **Not paid twice**: how a task ended is stored again until that succeeds, never the task repeated. An analysis that waited is skipped if another task had the same files read meanwhile. A second BookForge on the same data starts nothing (`held: "other"`).
- **Budget**: asked about when the task is added, unless it calls no Claude as things are (`costs`). The confirmation is stored with the task and counts for it alone.
- The same task of the same book (and chapter) waits or runs only once (`queue.already_queued`, a unique index).
- What a task needs (a script, for example) is checked when it is added, unless something of the same book is before it: that may still change it, so then only its start tells.
- What a result replaces is locked on its page from adding the task until the result is loaded, not only while it runs: anything typed meanwhile would be lost. Taking the task out of the queue unlocks the page. If the result cannot be loaded, the page stays locked and tries again. If another tab started the task and this one holds unsaved input, the author loads the result with a button.
- A plot variant is not updated, adopted or discarded while a task of it or its original runs or waits. The tasks of a discarded variant go with it, those of a book that has been missing for a minute too.
- Not in the queue: writing a chapter live, short single clicks (passage, one proposal, marketing, appendix), the book import and style training.

## Tasks
| Kind | Started by | Locks |
|---|---|---|
| `script_analysis` | Script tab, also after an upload | contradictions |
| `bible_from_script` | Story Bible tab; result `{created, skipped}` | nothing |
| `script_timeline` | Timeline tab | events from the script |

## API
- The features keep their start routes; those return the `QueuedTask` instead of the result: `POST /api/projects/{slug}/script-review/analyze`, `.../bible/from-script`, `.../script-timeline/generate`.
- `GET /api/jobs` ([jobs](jobs.md)) lists the tasks with `queue_id`, `place` (waiting, from 1), `result`, `error` and the status `waiting`; `JobList.held` says why the queue does not go on.
- `PUT /api/queue/order` `{ids}` (waiting tasks; IDs that started or went are ignored, missing ones stay behind), `POST /api/queue/resume`, `DELETE /api/queue/{id}` (waiting: out of the queue; ended: off the list). All return the `JobList`. Errors `queue.already_queued`, `queue.already_started`, `queue.not_found`.

## Code map
- `backend/app/jobs/queue/`: `tasks.py` (`register_task(kind, run, link, check, costs)`, called by each feature in its own module), `store.py` (table `job_queue` in `global.db`), `worker.py` (one thread while there is something to do, hold, retry when something else does the same), `service.py` (`add`, the entries of the job list, `busy`, `forget`). Router `api/queue.py`.
- A new task: its name in `JobKind`, a `ui.job.kind.<kind>` label, `register_task`, the route calls `queue.add(kind, slug)`.
- Frontend: `JobsProvider` loads the list once for all (`useJobs`), `useQueuedJob` follows one task on its page, `QueueStatus` shows its state there, `QueueHeld` the hold; `JobTray` with `JobTrayWaiting` (dragging and arrows). Texts `queue.json`.
- Tests: `backend/tests/test_job_queue.py`; the queue's thread runs inline in tests (`tests/helpers/queue.py`). End to end: `frontend/e2e/45-job-queue.spec.ts`, `api.run(path)` waits for a task.

## Slices
A slice starts from `main` once everything in "Depends on" is merged.

| # | Slice | Contains | Main files | Depends on | Branch |
|---|---|---|---|---|---|
| 1 | Queue and script | this file, roadmap file, table, worker, routes, tray with order; script analysis, Story Bible and timeline from the script (~1100 LoC) | `jobs/`, `JobTray`, `ScriptTab`, `BibleTab`, `ScriptTimelinePanel` | – | claude/job-queue-1-core |
| 2 | Remaining tasks | outline, plot plan, scene plans, book review, craft reviews, beta readers, fix proposals (wait for the review and the beta readers of the book), translation, content notes, autopilot; tasks with an own thread, a batch frees the queue (~1000 LoC) | `jobs/runner.py`, `jobs/server.py`, `OutlineEditor`, `StoryMatrix`, `BookReviewSection`, `BetaRunPanel`, `FixQueue`, `TranslationTab`, `AutopilotPanel` | 1 | claude/job-queue-2-features |
| 3 | Draft as a batch | "Write cheaper (batch)" beside the normal button: half the price, no live text; estimate, a paid batch is picked up after a restart as in `book/review_batch.py` (~600 LoC) | `generation/`, `ChapterView` | 2 | claude/job-queue-3-draft-batch |
