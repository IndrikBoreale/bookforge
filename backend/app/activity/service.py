"""Recording and reading the activity feed.

Features call `record(...)` after a notable step. Recording never fails the calling flow:
the feed is a convenience, so errors are only logged.
"""

import logging

from app.activity import store
from app.activity.models import ActivityEvent, ActivityKind
from app.projects import store as projects

log = logging.getLogger(__name__)


def record(slug: str, kind: ActivityKind, chapter: int | None = None, **params: int | str) -> None:
    try:
        store.append(slug, kind, chapter, **params)
    except Exception:
        log.exception("Recording the activity event %s failed", kind)


def for_project(slug: str, limit: int) -> list[ActivityEvent]:
    project = projects.get_project(slug)
    return store.latest(slug, project.title, limit)


def for_all(limit: int) -> list[ActivityEvent]:
    """The newest events across all projects; a project that fails to load is skipped."""
    events: list[ActivityEvent] = []
    for project in projects.list_projects():
        try:
            events.extend(store.latest(project.slug, project.title, limit))
        except Exception:
            log.exception("Reading the activity of %s failed", project.slug)
    events.sort(key=lambda e: (e.created_at, e.id), reverse=True)
    return events[:limit]
