"""Autopilot run state: which runs are active or cancelled, the run log in
autopilot/chapter-<n>.json, and the checks before a run may start."""

import logging
import threading

from app.activity import service as activity
from app.autopilot import settings as autopilot_settings
from app.autopilot.models import AutopilotRun
from app.chapters import store as chapters
from app.errors import bad_request, conflict
from app.projects import store as projects
from app.script_review import service as script_review

log = logging.getLogger(__name__)

_lock = threading.Lock()
_running: set[tuple[str, int]] = set()
_cancelled: set[tuple[str, int]] = set()


# --- Log --------------------------------------------------------------------------------


def _path(slug: str, number: int):
    return projects.project_dir(slug) / autopilot_settings.DIR / f"chapter-{number}.json"


def _save(slug: str, run: AutopilotRun) -> None:
    path = _path(slug, run.chapter)
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(run.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)


def record_end(slug: str, run: AutopilotRun) -> None:
    """Activity feed entry for a finished or failed run (cancelled runs are not listed)."""
    if run.status == "finished":
        activity.record(slug, "autopilot_finished", run.chapter)
    elif run.status == "failed":
        activity.record(slug, "autopilot_failed", run.chapter)


def load_run(slug: str, number: int) -> AutopilotRun | None:
    chapters.get_chapter(slug, number)
    path = _path(slug, number)
    if not path.is_file():
        return None
    try:
        run = AutopilotRun.model_validate_json(path.read_text("utf-8"))
    except ValueError:
        log.warning("Ignoring unreadable autopilot log %s", path)
        return None
    with _lock:
        alive = (slug, number) in _running
    if run.status == "running" and not alive:
        # The app was restarted during the run
        run = run.model_copy(update={"status": "interrupted", "stop_reason": "interrupted"})
    return run


def _latest_version(slug: str, number: int) -> int | None:
    versions = chapters.list_versions(slug, number)
    return versions[0].version if versions else None


# --- Start checks ---------------------------------------------------------------------


def _require_startable(slug: str, number: int, check_busy: bool = True) -> None:
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("autopilot.translation")
    chapter = chapters.require_editable(slug, number)
    if not chapter.beats.strip():
        raise bad_request("autopilot.no_beats", number=number)
    if chapter.version_count == 0:
        # Drafting follows the chapter workflow: approved plan, previous chapters accepted
        chapters.require_writable(slug, number)
    script_review.require_ready(slug)
    if check_busy:
        with _lock:
            if (slug, number) in _running:
                raise conflict("autopilot.running", number=number)


def any_running() -> bool:
    """Whether an autopilot run is active in any project (M22 retraining waits for it)."""
    with _lock:
        return bool(_running)
