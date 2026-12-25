"""What stopped a backup, as an error that names it: a file of the project that cannot be read, a
full disk, or a folder BookForge cannot write to. The exception itself goes to the log."""

import errno
import logging
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.backup.layout import _staging_root, extended
from app.config import get_settings
from app.errors import AppError, bad_request, conflict
from app.projects import store as projects
from app.projects.models import Project

log = logging.getLogger(__name__)

FULL = (errno.ENOSPC, errno.EDQUOT)
# Full disk and exceeded quota, for which Windows has no `errno`
WINDOWS_FULL = (39, 112, 1295)
SQLITE_FULL = 13
# Perm, busy, locked, read-only, I/O error, cannot open: something is in the way of the file.
# Anything else, e.g. a damaged database, is no lock.
SQLITE_IN_THE_WAY = (3, 5, 6, 8, 10, 14)


def database_error(exc: sqlite3.Error, source: Path) -> Exception:
    """The error of a database copy as the OSError it stands for, which names the file."""
    code = getattr(exc, "sqlite_errorcode", 0) & 0xFF
    if code == SQLITE_FULL:
        return OSError(errno.ENOSPC, str(exc))
    if code in SQLITE_IN_THE_WAY:
        return PermissionError(errno.EACCES, str(exc), str(source))
    return exc


def _is_full(exc: OSError) -> bool:
    return exc.errno in FULL or getattr(exc, "winerror", None) in WINDOWS_FULL


def _disk_full(folder: Path) -> AppError:
    return AppError(507, "backup.disk_full", folder=str(folder))


@contextmanager
def reading(title: str, source: Path) -> Iterator[None]:
    """While the files of the project `title` are copied into the work folder. `source` is what
    could not be read if the error names no file."""
    try:
        yield
    except OSError as exc:
        log.warning("%s could not be backed up", title, exc_info=True)
        data = get_settings().bookforge_data
        if _is_full(exc):
            raise _disk_full(data) from exc
        file = extended(Path(exc.filename or source))
        if file.is_relative_to(_staging_root()):
            raise AppError(500, "backup.work_folder", folder=str(data)) from exc
        root = extended(data)
        name = file.relative_to(root).as_posix() if file.is_relative_to(root) else file.name
        raise conflict("backup.unreadable", title=title, file=name) from exc


def read_project(slug: str) -> Project:
    # Its title is in the file that may be locked
    with reading(slug, projects.projects_root() / slug / projects.PROJECT_FILE):
        return projects.get_project(slug)


@contextmanager
def writing(folder: Path) -> Iterator[None]:
    """While the finished archive is written to `folder`."""
    try:
        yield
    except OSError as exc:
        log.warning("No backup could be written to %s", folder, exc_info=True)
        if _is_full(exc):
            raise _disk_full(folder) from exc
        raise bad_request("backup.folder_invalid", folder=str(folder)) from exc
