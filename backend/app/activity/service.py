"""Recording and reading the activity feed.

Features call `record(...)` after a notable step. Recording never fails the calling flow:
the feed is a convenience, so errors are only logged.
"""

import logging

from app.activity import store
from app.activity.models import ActivityEvent, ActivityKind
from app.projects import store as projects

log = logging.getLogger(__name__)

# project.db path -> (its mtime and size, title, limit read, events). A dashboard load reuses the
# events of every project whose database did not change, so it does not open each one.
_latest: dict[str, tuple[tuple[int, int], str, int, list[ActivityEvent]]] = {}


def record(slug: str, kind: ActivityKind, chapter: int | None = None, **params: int | str) -> None:
    try:
        store.append(slug, kind, chapter, **params)
        _forget(slug)
    except Exception:
        log.exception("Recording the activity event %s failed", kind)


def for_project(slug: str, limit: int) -> list[ActivityEvent]:
    project = projects.get_project(slug)
    return store.latest(slug, project.title, limit)


def for_all(limit: int) -> list[ActivityEvent]:
    """The newest events across all projects; a project that fails to load is skipped."""
    events: list[ActivityEvent] = []
    for project in projects.readable_projects(variants=True):
        try:
            events.extend(_cached_latest(project.slug, project.title, limit))
        except Exception:
            log.exception("Reading the activity of %s failed", project.slug)
    events.sort(key=lambda e: (e.created_at, e.id), reverse=True)
    return events[:limit]


def _cached_latest(slug: str, title: str, limit: int) -> list[ActivityEvent]:
    # Stamp taken before reading: a write during the read only costs one more read later.
    db = projects.project_dir(slug) / "project.db"
    stat = db.stat() if db.exists() else None
    stamp = (stat.st_mtime_ns, stat.st_size) if stat else (0, 0)
    cached = _latest.get(str(db))
    if cached and cached[0] == stamp and cached[1] == title and cached[2] >= limit:
        return cached[3][:limit]
    events = store.latest(slug, title, limit)
    _latest[str(db)] = (stamp, title, limit, events)
    return events


def _forget(slug: str) -> None:
    _latest.pop(str(projects.project_dir(slug) / "project.db"), None)
