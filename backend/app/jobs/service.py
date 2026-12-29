"""M27: one list of every long-running process across projects, with a time-left estimate."""

from datetime import UTC, datetime

from app.costs import tracker
from app.jobs import sources, store
from app.jobs.models import Job, JobList
from app.jobs.queue import service as queue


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


def list_jobs() -> JobList:
    now = datetime.now(UTC)
    jobs = sources.collect() + queue.jobs()
    for job in jobs:
        if job.status == "done" and job.finished_at is not None:
            store.record(job.id, job.kind, job.started_at, job.finished_at)
        job.eta_seconds = eta_seconds(job, now)
    running = sorted(
        (j for j in jobs if j.status == "running"), key=lambda j: j.started_at, reverse=True
    )
    waiting = [j for j in jobs if j.status == "waiting"]
    ended = sorted(
        (j for j in jobs if j.status not in ("running", "waiting")),
        key=lambda j: j.finished_at or j.started_at,
        reverse=True,
    )
    return JobList(jobs=running + waiting + ended, last_call=tracker.last_call(), held=queue.held())
