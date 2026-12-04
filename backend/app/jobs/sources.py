"""Collectors that turn each feature's own job status into `Job` entries (M27).

Batch API jobs (beta readers, translation, auto-fix) only move on when they are polled.
The registry polls them too, at most every ADVANCE_EVERY seconds per project, and books
the cost to the job's project like the feature's own status route does.
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.costs.tracker import usage_context
from app.errors import AppError
from app.jobs.models import Job, JobStatus
from app.projects.models import Project

log = logging.getLogger(__name__)

RECENT = timedelta(minutes=15)  # finished jobs stay listed this long
ADVANCE_EVERY = 20.0

_advanced: dict[tuple[str, str], float] = {}
_first_seen: dict[str, datetime] = {}
# Old autopilot logs already read once in this process, by modification time: such a log
# changes only by being written again (a run interrupted by a restart is recorded on its
# first read, which writes it)
_settled: dict[str, float] = {}


def when(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def recent(status: JobStatus, finished: datetime | None) -> bool:
    return status == "running" or (finished is not None and datetime.now(UTC) - finished <= RECENT)


def _poll(kind: str, slug: str, action: str, poll: Callable, latest: Callable):
    """The feature's poll (which advances a batch) now and then, otherwise its last state."""
    key = (kind, slug)
    now = time.monotonic()
    if now - _advanced.get(key, -ADVANCE_EVERY) < ADVANCE_EVERY:
        return latest(slug)
    _advanced[key] = now
    try:
        with usage_context(project=slug, chapter=None, action=action):
            return poll(slug)
    except Exception:
        log.warning("Polling %s of %s for the job list failed", kind, slug, exc_info=True)
        return latest(slug)


def autopilot(project: Project) -> list[Job]:
    from app.autopilot import state

    folder = state._path(project.slug, 1).parent
    if not folder.is_dir():
        return []
    cutoff = time.time() - RECENT.total_seconds()
    jobs = []
    for path in folder.glob("chapter-*.json"):
        number = int(path.stem.split("-")[1])
        mtime = path.stat().st_mtime
        old = mtime < cutoff and (project.slug, number) not in state.RUNNING
        if old and _settled.get(str(path)) == mtime:
            continue
        if old:
            _settled[str(path)] = mtime
        try:
            run = state.load_run(project.slug, number)
        except AppError:  # the chapter was deleted, its log is left over
            continue
        if run is None:
            continue
        status: JobStatus = {
            "running": "running",
            "finished": "done",
            "cancelled": "cancelled",
            "interrupted": "interrupted",
        }.get(run.status, "failed")
        finished = when(run.finished_at)
        if not recent(status, finished):
            continue
        running = status == "running"
        jobs.append(
            Job(
                id=f"autopilot:{project.slug}:{number}:{run.started_at.isoformat()}",
                kind="autopilot",
                project=project.slug,
                project_title=project.title,
                chapter=number,
                status=status,
                phase=run.step if running else run.stop_reason,
                done=max(0, len(run.rounds) - 1) if running else len(run.rounds),
                total=run.max_iterations + 1,
                started_at=when(run.started_at),
                finished_at=finished,
                cancel_path=(
                    f"/api/projects/{project.slug}/chapters/{number}/autopilot/cancel"
                    if running
                    else None
                ),
                link=f"/projects/{project.slug}/chapters/{number}",
            )
        )
    return jobs


def _batch_status(status: str) -> JobStatus:
    return {"in_progress": "running", "ended": "done"}.get(status, "failed")


def beta_readers(project: Project) -> list[Job]:
    from app.beta_readers import jobs as beta

    job = _poll("beta_readers", project.slug, "beta_readers", beta.poll, beta.latest_job)
    if job is None:
        return []
    status = _batch_status(job.status)
    finished = when(job.finished_at)
    if not recent(status, finished):
        return []
    counts = job.counts or {}
    return [
        Job(
            id=f"beta_readers:{project.slug}:{job.id}",
            kind="beta_readers",
            project=project.slug,
            project_title=project.title,
            status=status,
            phase=job.phase,
            done=counts.get("succeeded", 0) + counts.get("errored", 0),
            total=sum(counts.values()),
            started_at=when(job.created_at),
            finished_at=finished,
            link=f"/projects/{project.slug}/beta-readers",
        )
    ]


def _states_job(kind, project: Project, job, states: dict, link: str) -> list[Job]:
    status = _batch_status(job.status)
    finished = when(job.finished_at)
    if not recent(status, finished):
        return []
    return [
        Job(
            id=f"{kind}:{project.slug}:{job.id}",
            kind=kind,
            project=project.slug,
            project_title=project.title,
            status=status,
            done=sum(1 for s in states.values() if s != "pending"),
            total=len(states),
            started_at=when(job.created_at),
            finished_at=finished,
            link=link,
        )
    ]


def translation(project: Project) -> list[Job]:
    if not project.translation_of:
        return []
    from app.translation import batch

    job = _poll("translation", project.slug, "translation", batch.poll, batch.latest_job)
    if job is None:
        return []
    link = f"/projects/{project.slug}/translation"
    return _states_job("translation", project, job, job.chapters, link)


def autofix(project: Project) -> list[Job]:
    from app.autofix import queue

    job = _poll("autofix", project.slug, "autofix_propose", queue.poll, queue.latest_job)
    if job is None:
        return []
    return _states_job("autofix", project, job, job.states, f"/projects/{project.slug}/book")


def book_import(project: Project) -> list[Job]:
    from app.book_import import service

    if not service.is_running(project.slug):
        _first_seen.pop(project.slug, None)
        return []
    state = service.status(project.slug)
    started = _first_seen.setdefault(project.slug, datetime.now(UTC))
    return [
        Job(
            id=f"book_import:{project.slug}:{started.isoformat()}",
            kind="book_import",
            project=project.slug,
            project_title=project.title,
            status="running",
            done=state.done,
            total=state.total,
            started_at=started,
            link=f"/projects/{project.slug}/chapters",
        )
    ]


def retrain() -> list[Job]:
    from app.retrain import runner

    run = runner.status().run
    if run is None:
        return []
    status: JobStatus = {
        "waiting_gpu": "running",
        "running": "running",
        "cancelling": "running",
        "swapped": "done",
        "kept": "done",
        "cancelled": "cancelled",
    }.get(run.status, "failed")
    finished = when(run.finished_at)
    if not recent(status, finished):
        return []
    running = status == "running"
    return [
        Job(
            id=f"retrain:{run.id}",
            kind="retrain",
            status=status,
            phase=(run.phase or run.status) if running else run.status,
            done=run.progress,
            total=100,
            started_at=when(run.started_at),
            finished_at=finished,
            cancel_path=(
                "/api/style-model/retrain/cancel"
                if run.status in ("waiting_gpu", "running")
                else None
            ),
            link="/style-model",
        )
    ]


def server_jobs(project: Project) -> list[Job]:
    """Scene plans and the whole-book review running as background threads (runner.py)."""
    from app.jobs import runner

    found = []
    for job in runner.for_project(project.slug):
        if not recent(job.status, job.finished_at):
            continue
        running = job.status == "running"
        plans = job.kind == "scene_plans"
        base = f"/api/projects/{project.slug}"
        found.append(
            Job(
                id=f"{job.kind}:{project.slug}:{job.started_at.isoformat()}",
                kind=job.kind,
                project=project.slug,
                project_title=project.title,
                chapter=int(job.phase) if plans and running and job.phase else None,
                status=job.status,
                phase=None if plans else job.phase,
                done=job.done,
                total=job.total,
                started_at=job.started_at,
                finished_at=job.finished_at,
                cancel_path=(
                    (
                        f"{base}/chapters/planning/beats/cancel"
                        if plans
                        else f"{base}/book/review/job/cancel"
                    )
                    if running
                    else None
                ),
                link=f"/projects/{project.slug}/{'chapters' if plans else 'book'}",
            )
        )
    return found


PROJECT_SOURCES = (autopilot, beta_readers, translation, autofix, book_import, server_jobs)
