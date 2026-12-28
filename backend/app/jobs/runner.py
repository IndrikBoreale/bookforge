"""M27: work that used to run in the browser or inside one long request, as background
threads with progress per step (scene plans for many chapters, the whole-book review).

The last job per kind and project is kept in jobs/<kind>.json in the project folder and
written on every step. A job still "running" there without a live thread was stopped by a
restart: it reads as "interrupted" (finished_at is when that was noticed) and is not
resumed on its own, that would spend money. The results themselves (scene plans, the review
report) are stored by the features as before.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from app import jsonfile
from app.busy import Busy
from app.costs.tracker import UsageContext, usage_context
from app.errors import AppError
from app.jobs import threads
from app.projects import store as projects

log = logging.getLogger(__name__)

ServerKind = Literal["scene_plans", "book_review", "book_import", "craft_reviews", "content_notes"]
KINDS: tuple[ServerKind, ...] = (
    "scene_plans",
    "book_review",
    "book_import",
    "craft_reviews",
    "content_notes",
)
DIR = "jobs"


class ServerJob(BaseModel):
    kind: ServerKind
    project: str
    status: Literal["running", "done", "failed", "cancelled", "interrupted"] = "running"
    phase: str | None = None
    done: int = 0
    total: int = 0
    started_at: datetime
    finished_at: datetime | None = None
    error: dict | None = None


class Cancelled(Exception):
    """Raised by `JobHandle.step` once the author asked to stop."""


class JobHandle:
    """What the work function sees: report progress, check for a stop request."""

    def __init__(self, job: ServerJob) -> None:
        self.job = job

    def step(self, phase: str | None = None, done: int | None = None) -> None:
        if (self.job.kind, self.job.project) in _cancel:
            raise Cancelled
        before = (self.job.phase, self.job.done)
        if phase is not None:
            self.job.phase = phase
        if done is not None:
            self.job.done = done
        if (self.job.phase, self.job.done) != before:
            _save(self.job)


_running = Busy()
_jobs: dict[tuple[str, str], ServerJob] = {}
_cancel: set[tuple[str, str]] = set()
_lock = threading.Lock()


def _path(kind: ServerKind, slug: str):
    return projects.project_dir(slug) / DIR / f"{kind}.json"


def _save(job: ServerJob) -> None:
    """Progress on disk is a convenience: a failed write never stops the job."""
    try:
        jsonfile.write_model(_path(job.kind, job.project), job)
    except Exception:
        log.warning("Saving the %s job of %s failed", job.kind, job.project, exc_info=True)


def _load(kind: ServerKind, slug: str) -> ServerJob | None:
    job = jsonfile.read_model(_path(kind, slug), ServerJob)
    if job is None or job.kind != kind or job.project != slug:
        return None
    if job.status == "running" and (kind, slug) not in _running:
        job.status = "interrupted"
        job.finished_at = datetime.now(UTC)
        _save(job)
    return job


def start(
    kind: ServerKind, slug: str, total: int, action: str, work: Callable[[JobHandle], None]
) -> ServerJob:
    """Runs `work` in a background thread; one job per kind and project at a time."""
    key = (kind, slug)
    _running.acquire(key, "jobs.already_running")
    job = ServerJob(kind=kind, project=slug, total=total, started_at=datetime.now(UTC))
    with _lock:
        _jobs[key] = job
        _cancel.discard(key)
    _save(job)
    # A thread starts with an empty context: book costs to the project explicitly
    ctx = UsageContext(project=slug, chapter=None, action=action)

    def run() -> None:
        try:
            with usage_context(ctx):
                work(JobHandle(job))
            job.status = "done"
        except Cancelled:
            job.status = "cancelled"
        except AppError as exc:
            job.status = "failed"
            job.error = exc.detail
        except Exception:
            log.exception("Background job %s of %s failed", kind, slug)
            job.status = "failed"
            job.error = {"code": "unknown", "params": {}}
        finally:
            job.finished_at = datetime.now(UTC)
            _save(job)
            _cancel.discard(key)
            _running.release(key)

    threads.spawn(run, name=f"job-{kind}")
    return job


def get(kind: ServerKind, slug: str) -> ServerJob | None:
    """The live job, else the last one on disk (e.g. from before a restart)."""
    key = (kind, slug)
    with _lock:
        job = _jobs.get(key)
        if job is None:
            job = _load(kind, slug)
            if job is not None:
                _jobs[key] = job
        return job


def is_running(kind: ServerKind, slug: str) -> bool:
    """Without reading the job file: `get` stores there that a restart ended a job."""
    return (kind, slug) in _running


def cancel(kind: ServerKind, slug: str) -> ServerJob:
    """Asks a running job to stop after its current step."""
    job = get(kind, slug)
    if job is None or job.status != "running":
        raise AppError(409, "jobs.not_running")
    _cancel.add((kind, slug))
    return job


def for_project(slug: str) -> list[ServerJob]:
    return [job for kind in KINDS if (job := get(kind, slug)) is not None]
