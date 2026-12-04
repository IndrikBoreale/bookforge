"""M27: work that used to run in the browser or inside one long request, as background
threads with progress per step (scene plans for many chapters, the whole-book review).

State lives in this process only: after a restart there is no running job, and the
finished state of the last job per kind and project is gone too. The results themselves
(scene plans, the review report) are stored by the features as before.
"""

import logging
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from app.busy import Busy
from app.costs.tracker import UsageContext, usage_context
from app.errors import AppError

log = logging.getLogger(__name__)

ServerKind = Literal["scene_plans", "book_review"]


class ServerJob(BaseModel):
    kind: ServerKind
    project: str
    status: Literal["running", "done", "failed", "cancelled"] = "running"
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
        if phase is not None:
            self.job.phase = phase
        if done is not None:
            self.job.done = done


_running = Busy()
_jobs: dict[tuple[str, str], ServerJob] = {}
_cancel: set[tuple[str, str]] = set()
_lock = threading.Lock()


def _thread(target: Callable[[], None]) -> None:
    threading.Thread(target=target, daemon=True, name="server-job").start()


# Replaceable in tests to run jobs synchronously
spawn: Callable[[Callable[[], None]], None] = _thread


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
            _cancel.discard(key)
            _running.release(key)

    spawn(run)
    return job


def get(kind: ServerKind, slug: str) -> ServerJob | None:
    with _lock:
        return _jobs.get((kind, slug))


def cancel(kind: ServerKind, slug: str) -> ServerJob:
    """Asks a running job to stop after its current step."""
    job = get(kind, slug)
    if job is None or job.status != "running":
        raise AppError(409, "jobs.not_running")
    _cancel.add((kind, slug))
    return job


def for_project(slug: str) -> list[ServerJob]:
    with _lock:
        return [job for (_kind, project), job in _jobs.items() if project == slug]
