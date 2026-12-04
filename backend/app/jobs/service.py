"""M27: one list of every long-running process across projects, with a time-left estimate."""

import logging
from datetime import UTC, datetime

from app.jobs import sources, store
from app.jobs.models import Job, JobList
from app.projects import store as projects

log = logging.getLogger(__name__)


def eta_seconds(job: Job, now: datetime) -> int | None:
    """From the progress so far when there is any, else from earlier jobs of the kind."""
    if job.status != "running":
        return None
    elapsed = max(0.0, (now - job.started_at).total_seconds())
    if 0 < job.done < job.total:
        return round(elapsed / job.done * (job.total - job.done))
    typical = store.typical_seconds(job.kind)
    if typical is None:
        return None
    return round(max(0.0, typical - elapsed))


def _collect() -> list[Job]:
    found: list[Job] = []
    for project in projects.list_projects():
        for source in sources.PROJECT_SOURCES:
            try:
                found += source(project)
            except Exception:
                log.warning(
                    "Job source %s failed for %s", source.__name__, project.slug, exc_info=True
                )
    try:
        found += sources.retrain()
    except Exception:
        log.warning("Job source retrain failed", exc_info=True)
    return found


def list_jobs() -> JobList:
    now = datetime.now(UTC)
    jobs = _collect()
    for job in jobs:
        if job.status == "done" and job.finished_at is not None:
            store.record(job.id, job.kind, job.started_at, job.finished_at)
        job.eta_seconds = eta_seconds(job, now)
    running = sorted(
        (j for j in jobs if j.status == "running"), key=lambda j: j.started_at, reverse=True
    )
    ended = sorted(
        (j for j in jobs if j.status != "running"),
        key=lambda j: j.finished_at or j.started_at,
        reverse=True,
    )
    return JobList(jobs=running + ended)
