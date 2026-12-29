# Activity feed

Spec for the activity feed (M24). Status and decisions: [roadmap](../roadmap/index.md).

## M24 Activity feed
A short list of what recently happened in a book, e.g. "Chapter 10 drafted · 12 min. ago", "Beta reader report ready", "Contradiction in ch. 9". It is shown on the home page (all projects) and next to the chapter list of a project. It completes the M23 platform look, whose approved mockup had the feed but needed a backend event log first.

### Event log
- Append-only table `activity_events` in `project.db` (migration `202612032100_activity.py`): `id`, `kind`, `chapter` (nullable), `params` (JSON, small values for the UI text), `created_at`. Events are never edited or deleted; deleting a project deletes its log with it.
- Package `backend/app/activity/`: `models.py` (`ActivityKind`, `ActivityEvent`), `store.py` (`append`, `latest`), `service.py` (`record`, `for_project`, `for_all`).
- `service.record(slug, kind, chapter, **params)` never raises: the feed is a convenience, a failure is only logged and never disturbs the flow that recorded it.

### Recorded events
| Kind | Recorded in | Params |
|---|---|---|
| `chapter_drafted` | `generation/pipeline.py`, after a draft, rewrite or whole-chapter fix is saved | `version_kind` (`generated`, `regenerated`, `fix`) |
| `chapter_approved` | `api/chapters.py` `approve` | – |
| `check_done` | `api/chapters.py` `check` (automatic check, M4) | `count` (issues) |
| `contradictions_found` | `api/timeline.py` state check (M12), only when it finds conflicts | `count` |
| `beta_report_done` | `beta_readers/jobs.py` `_finish` (M21) | `count` (chapters read) |
| `autopilot_finished`, `autopilot_failed` | `autopilot/state.py` `record_end`, called at the end of a run (M19); cancelled runs are not listed | – |

Further flows add a kind to `ActivityKind`, a `record(...)` call, an icon in `ActivityFeed.tsx` and a text under `activity.kind.<kind>`.

### API
- `GET /api/projects/{slug}/activity?limit=20`: newest events of one project, newest first. Unknown project: `project.not_found`.
- `GET /api/activity?limit=20`: newest events across all projects (merged by time); a project whose log cannot be read is skipped. Every event carries `project` and `project_title`.
- `limit` is 1 to 100 (422 otherwise).

### UI
- `components/ActivityFeed.tsx` (calls in `activityApi.ts`, texts `i18n/{de,en}/activity.json`): a card with one line per event, a lucide icon with a tone (`ok`, `warn`, `bad`), the text and a relative time (`Intl.RelativeTimeFormat`, exact time as tooltip). Each line links to the chapter, or to the beta readers tab for a report. Loading shows a `Skeleton`, an empty log an `EmptyState`.
- Home page: in the closed section "Numbers and activity" at the end, with the project title in each line; hidden when there are no projects.
- Project: in the chapters tab, as a 300 px column beside the chapter list (stacked below 1100 px).
- The feed loads when the page opens; there is no live update.
