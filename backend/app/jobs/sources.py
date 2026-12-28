"""Turns the registered job kinds (`jobs/registry.py`) into `Job` entries (M27), plus the
helpers the features' collectors share.

Batch API jobs (beta readers, translation, auto-fix) only move on when they are polled.
The job list polls them too (`polled`), at most every ADVANCE_EVERY seconds per project and
kind, and books the cost to the job's project like the feature's own status route does.
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from app.costs.tracker import usage_context
from app.jobs import registry
from app.jobs.models import Job, JobStatus
from app.jobs.registry import Entry
from app.projects import store as projects
from app.projects.models import Project

log = logging.getLogger(__name__)

RECENT = timedelta(minutes=15)  # finished jobs stay listed this long
ADVANCE_EVERY = 20.0

_advanced: dict[tuple[str, str], float] = {}


def when(value: datetime | str | None) -> datetime | None:
    if value is None:
        return None
    moment = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def recent(status: JobStatus, finished: datetime | None) -> bool:
    return status == "running" or (finished is not None and datetime.now(UTC) - finished <= RECENT)


def polled(kind: str, slug: str, action: str, poll: Callable, latest: Callable):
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


def batch_entry(job, done: int, total: int, phase: str | None = None) -> list[Entry]:
    """A Batch API job (`id`, `status`, `created_at`, `finished_at`) as a job list entry."""
    if job is None:
        return []
    status: JobStatus = {"in_progress": "running", "ended": "done"}.get(job.status, "failed")
    started, finished = when(job.created_at), when(job.finished_at)
    return [Entry(str(job.id), status, started, finished, phase, done, total)]


def _job(kind: registry.Kind, project: Project | None, entry: Entry) -> Job:
    slug = project.slug if project else None
    running = entry.status == "running" and entry.cancellable
    return Job(
        id=":".join(p for p in (kind.name, slug, entry.run) if p),
        kind=kind.name,
        project=slug,
        project_title=project.title if project else None,
        chapter=entry.chapter,
        status=entry.status,
        phase=entry.phase,
        done=entry.done,
        total=entry.total,
        started_at=entry.started_at,
        finished_at=entry.finished_at,
        cancel_path=kind.cancel(slug, entry) if kind.cancel and running else None,
        link=kind.link(slug, entry),
    )


def _from(kind: registry.Kind, project: Project | None) -> list[Job]:
    try:
        entries = kind.collect(project)
    except Exception:
        where = project.slug if project else "global"
        log.warning("Job source %s failed for %s", kind.name, where, exc_info=True)
        return []
    return [_job(kind, project, e) for e in entries if recent(e.status, e.finished_at)]


def collect() -> list[Job]:
    """Every registered kind's recent jobs; a failing source is logged and left out."""
    kinds = registry.kinds()
    found: list[Job] = []
    for project in projects.readable_projects(variants=True):
        for kind in kinds:
            if kind.scope == "project":
                found += _from(kind, project)
    for kind in kinds:
        if kind.scope == "global":
            found += _from(kind, None)
    return found


def running(slug: str) -> list[Job]:
    """A project's running jobs, for work that must not happen meanwhile. Unlike the job list
    this fails if a source does: not knowing is no reason to go on."""
    project = projects.get_project(slug)
    kinds = [kind for kind in registry.kinds() if kind.scope == "project"]
    return [
        _job(kind, project, entry)
        for kind in kinds
        for entry in kind.collect(project)
        if entry.status == "running"
    ]
