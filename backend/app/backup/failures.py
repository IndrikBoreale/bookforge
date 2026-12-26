"""The last automatic backup of a project that failed, for a note on its pages until a backup works
again (#488).

One file per project in `data/backup-failures/`, not in its folder: it says nothing about the book,
so no backup, copy or variant takes it along."""

import logging
import threading
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.backup.models import BackupFailure
from app.config import get_settings
from app.errors import AppError
from app.projects import store as projects
from app.projects.models import Project

log = logging.getLogger(__name__)


class _Stored(BackupFailure):
    book_created_at: datetime | None  # Tells two books with the same slug apart


_lock = threading.Lock()
# What a file should say but does not, because it could not be written or deleted: a full drive
# stops the backup and this record alike
_unwritten: dict[Path, _Stored | None] = {}


def _path(slug: str) -> Path:
    return get_settings().bookforge_data / "backup-failures" / f"{slug}.json"


def _store(slug: str, failure: _Stored | None) -> None:
    path = _path(slug)
    with _lock:
        try:
            if failure:
                jsonfile.write_model(path, failure)
            else:
                jsonfile.retry(lambda: path.unlink(missing_ok=True))
            _unwritten.pop(path, None)
        except OSError:
            log.warning("%s is kept in memory only", path, exc_info=True)
            _unwritten[path] = failure


def record(slug: str, exc: Exception) -> None:
    """Nothing for a project that went meanwhile, e.g. a discarded variant."""
    detail = exc.detail if isinstance(exc, AppError) else {"code": "unknown", "params": {}}
    created_at = None
    try:
        project = projects.stored(slug)
        if project is None:
            return
        created_at = project.created_at
    except Exception:  # It is there, and perhaps this is why there is no backup
        log.warning("%s cannot be read", slug, exc_info=True)
    _store(slug, _Stored(at=datetime.now(UTC), book_created_at=created_at, **detail))


def clear(slug: str) -> None:
    """A backup worked, or another state of the project is in its place."""
    _store(slug, None)


def current(project: Project) -> BackupFailure | None:
    path = _path(project.slug)
    with _lock:
        failure = _unwritten[path] if path in _unwritten else jsonfile.read_model(path, _Stored)
    # Of a former project with this slug, whose folder was deleted by hand
    if failure and failure.book_created_at not in (None, project.created_at):
        return None
    return failure
