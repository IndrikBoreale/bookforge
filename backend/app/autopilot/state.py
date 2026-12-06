"""Autopilot run state: which runs are active or cancelled, the run log in
autopilot/chapter-<n>.json, and the checks before a run may start."""

import logging
import threading
import time
from datetime import UTC, datetime

from app import jsonfile
from app.activity import service as activity
from app.autopilot import settings as autopilot_settings
from app.autopilot.models import AutopilotRun, Round
from app.busy import Busy
from app.chapters import store as chapters
from app.errors import AppError, bad_request, conflict
from app.hooks import on_chapter_deleted
from app.jobs.registry import Entry, register_kind
from app.jobs.sources import RECENT, when
from app.projects import store as projects
from app.script_review import service as script_review

log = logging.getLogger(__name__)

# Active runs, key (slug, number); a cancel request is only recorded for an active run
RUNNING = Busy()
_cancel_lock = threading.Lock()
_cancelled: set[tuple[str, int]] = set()


# --- Log --------------------------------------------------------------------------------


def _path(slug: str, number: int):
    return projects.project_dir(slug) / autopilot_settings.DIR / f"chapter-{number}.json"


def _save(slug: str, run: AutopilotRun) -> None:
    jsonfile.write_model(_path(slug, run.chapter), run)


@on_chapter_deleted
def delete_log(slug: str, number: int) -> None:
    """A running run keeps its log."""
    if (slug, number) not in RUNNING:
        _path(slug, number).unlink(missing_ok=True)


def request_cancel(slug: str, number: int) -> None:
    with _cancel_lock:
        if (slug, number) in RUNNING:
            _cancelled.add((slug, number))


def is_cancelled(slug: str, number: int) -> bool:
    with _cancel_lock:
        return (slug, number) in _cancelled


def begin(slug: str, number: int) -> None:
    """Mark the run as active and clear an old cancel request."""
    with _cancel_lock:
        _cancelled.discard((slug, number))
    RUNNING.claim((slug, number))


def end(slug: str, number: int) -> None:
    RUNNING.release((slug, number))
    with _cancel_lock:
        _cancelled.discard((slug, number))


def record_end(slug: str, run: AutopilotRun) -> None:
    """Activity feed entry for a finished or failed run (cancelled runs are not listed)."""
    if run.status == "finished":
        activity.record(slug, "autopilot_finished", run.chapter)
    elif run.status == "failed":
        activity.record(slug, "autopilot_failed", run.chapter)


def load_run(slug: str, number: int) -> AutopilotRun | None:
    chapters.get_chapter(slug, number)
    run = jsonfile.read_model(_path(slug, number), AutopilotRun)
    if run is None:
        return None
    if run.status == "running" and (slug, number) not in RUNNING:
        # The app was restarted during the run: recorded once, with the time it was noticed,
        # so the job list shows it for a while like any other ended run
        run = run.model_copy(
            update={
                "status": "interrupted",
                "stop_reason": "interrupted",
                "step": "done",
                "finished_at": datetime.now(UTC),
            }
        )
        try:
            _save(slug, run)
        except OSError:
            log.warning("Recording the interrupted autopilot run of %s failed", slug)
    return run


def _latest_version(slug: str, number: int) -> int | None:
    versions = chapters.list_versions(slug, number)
    return versions[0].version if versions else None


# --- Start checks ---------------------------------------------------------------------


def _require_startable(slug: str, number: int, check_busy: bool = True) -> None:
    project = projects.get_project(slug)
    projects.require_original(project, "autopilot.translation")
    chapter = chapters.require_editable(slug, number)
    if not chapter.beats.strip():
        raise bad_request("autopilot.no_beats", number=number)
    if chapter.version_count == 0:
        # Drafting follows the chapter workflow: approved plan, previous chapters accepted
        chapters.require_writable(slug, number)
    script_review.require_ready(slug)
    if check_busy and (slug, number) in RUNNING:
        raise conflict("autopilot.running", number=number)


def any_running() -> bool:
    """Whether an autopilot run is active in any project (M22 retraining waits for it)."""
    return bool(RUNNING)


def close_round(run: AutopilotRun, round_: Round, spent: float) -> None:
    """M27: end time and cost of a round (running total and its own share); called after
    its checks and again after its rewrites."""
    round_.finished_at = datetime.now(UTC)
    round_.cost_usd = round(spent, 6)
    before = run.rounds[-2].cost_usd if len(run.rounds) > 1 else run.draft_cost_usd
    round_.cost_delta_usd = round(max(0.0, round_.cost_usd - before), 6)


# --- Job list ---------------------------------------------------------------------------

# Old logs already read once in this process, by modification time: such a log changes only
# by being written again (a run interrupted by a restart is recorded on its first read)
_settled: dict[str, float] = {}
_STATUS = {"finished": "done"}  # running, cancelled and interrupted keep their name


def _listed(project) -> list[Entry]:
    folder = _path(project.slug, 1).parent
    if not folder.is_dir():
        return []
    cutoff = time.time() - RECENT.total_seconds()
    entries = []
    for path in folder.glob("chapter-*.json"):
        number = int(path.stem.split("-")[1])
        mtime = path.stat().st_mtime
        old = mtime < cutoff and (project.slug, number) not in RUNNING
        if old and _settled.get(str(path)) == mtime:
            continue
        if old:
            _settled[str(path)] = mtime
        try:
            run = load_run(project.slug, number)
        except AppError:  # the chapter was deleted, its log is left over
            continue
        if run is None:
            continue
        status = _STATUS.get(run.status, run.status)
        if status not in ("running", "done", "cancelled", "interrupted"):
            status = "failed"
        running = status == "running"
        entries.append(
            Entry(
                run=f"{number}:{run.started_at.isoformat()}",
                status=status,
                started_at=when(run.started_at),
                finished_at=when(run.finished_at),
                phase=run.step if running else run.stop_reason,
                done=max(0, len(run.rounds) - 1) if running else len(run.rounds),
                total=run.max_iterations + 1,
                chapter=number,
            )
        )
    return entries


register_kind(
    "autopilot",
    _listed,
    link=lambda slug, e: f"/projects/{slug}/chapters/{e.chapter}",
    cancel=lambda slug, e: f"/api/projects/{slug}/chapters/{e.chapter}/autopilot/cancel",
)
