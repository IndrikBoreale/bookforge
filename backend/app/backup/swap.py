"""Puts a finished project folder in the place of a project (import, adopting a plot variant).

Either the new project is there as a whole or the old one is. Windows refuses to move a folder
while a file in it is open, usually for a moment only, so every move is tried again briefly.

In `.restore/` meanwhile: `replaced-<slug>.<random>`, the old project, and next to it a file
`….running` until the replacement is finished. Only the two together tell `recover` to put the
old project back, never the state of the project folder: a request that still ran may have
written into it."""

import errno
import logging
import shutil
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app import jsonfile
from app.backup.layout import _staging_root
from app.errors import AppError
from app.projects import store as projects

log = logging.getLogger(__name__)

REPLACED = "replaced-"
RUNNING = ".running"
# What was in a place and is kept, because it may be all there is of something
DISPLACED = "displaced-"
STRAY = "stray-"
# Work folders nobody needs once BookForge was stopped. Not `old-`: up to version 1.17 that was
# a project itself.
LEFTOVERS = ("export-*", "import-*", "adopt-*", "variant-*", "discarded-*", f"{STRAY}*")
# Younger ones may belong to a BookForge that runs: a second one cleans up before it notices
LEFTOVER_SECONDS = 24 * 3600


def _aside(folder: Path, prefix: str) -> Path:
    """Moves `folder` to a name of its own in `.restore/`. Short, as the paths in it may be
    almost as long as Windows allows."""
    target = _staging_root() / f"{prefix}{folder.name.split('.')[0]}.{uuid.uuid4().hex[:8]}"
    folder.replace(target)
    return target


def _keep(folder: Path) -> None:
    log.warning("Kept %s as %s", folder, _aside(folder, DISPLACED))


def _delete(folder: Path) -> None:
    """Under another name first: what cannot be deleted must not look like a project."""
    shutil.rmtree(_aside(folder, STRAY), ignore_errors=True)


def place(new: Path, folder: Path, *, keep: bool) -> None:
    """Moves `new` to `folder`. What is there, although nothing should be, goes: a request that
    saved while the place was empty makes the folder anew. With `keep` it is kept."""
    if folder.exists():
        (_keep if keep else _delete)(folder)
    try:
        new.replace(folder)
    except OSError as exc:
        # Made anew just now: Windows calls that access denied, which `retry` waits for
        if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
            raise PermissionError(exc.errno, exc.strerror, str(folder)) from exc
        raise


@contextmanager
def replacing(folder: Path, new: Path) -> Iterator[None]:
    """`new` is in the place of `folder`, if there is one, while the block runs. If a move or
    the block fails, everything is as before. An OSError of the moves is raised as it is."""
    old = _staging_root() / f"{REPLACED}{folder.name}.{uuid.uuid4().hex[:8]}"
    exists = folder.exists()
    if exists:
        _marker(old).touch()
        try:
            jsonfile.retry(lambda: folder.replace(old))
        except BaseException:
            _marker(old).unlink(missing_ok=True)
            raise
    try:
        jsonfile.retry(lambda: place(new, folder, keep=False))
        yield
        if exists:
            _finish(old)
    except BaseException:
        _put_back(old if exists else None, folder, new)
        raise
    # A former attempt that could not be put back: from now on this project is the valid one
    for former in _unfinished(folder.name):
        try:
            jsonfile.retry(lambda former=former: _keep(former))
            _marker(former).unlink(missing_ok=True)
        except OSError:
            log.exception("%s would be put back at the next start", former)


def _marker(old: Path) -> Path:
    return old.with_name(old.name + RUNNING)


def _unfinished(slug: str) -> list[Path]:
    found = _staging_root().glob(f"{REPLACED}{slug}.*")
    return [old for old in found if old.is_dir() and _marker(old).exists()]


def _finish(old: Path) -> None:
    """From here on the new project is the valid one: `recover` needs `old` and its marker, so
    it is enough that one of them can go."""
    try:
        jsonfile.retry(lambda: _marker(old).unlink(missing_ok=True))
    except OSError:
        jsonfile.retry(lambda: _delete(old))
        return
    try:
        jsonfile.retry(lambda: _delete(old))
    except OSError:
        log.warning("%s goes at the next start", old, exc_info=True)


def _put_back(old: Path | None, folder: Path, new: Path) -> None:
    try:
        if old:
            jsonfile.retry(lambda: place(old, folder, keep=False))
        elif folder.exists():
            jsonfile.retry(lambda: folder.replace(new))
    except OSError as exc:
        log.exception("%s could not be put back", folder.name)
        code = "backup.not_put_back" if old else "backup.import_incomplete"
        # i18n-codes: backup.not_put_back backup.import_incomplete
        raise AppError(500, code, slug=folder.name) from exc
    if old:
        try:
            _marker(old).unlink(missing_ok=True)
        except OSError:  # Without its folder it means nothing, and the next start removes it
            log.warning("%s could not be deleted", _marker(old), exc_info=True)


def recover() -> None:
    """At the start: BookForge was stopped while a project was being replaced."""
    root = _staging_root()
    for old in sorted(root.glob(f"{REPLACED}*")):
        try:
            if old.is_dir():
                _repair(old)
            elif not old.with_name(old.name.removesuffix(RUNNING)).exists():
                old.unlink()
        except OSError:
            log.exception("Could not repair %s", old)
    for pattern in LEFTOVERS:
        for path in root.glob(pattern):
            if time.time() - path.stat().st_mtime > LEFTOVER_SECONDS:
                shutil.rmtree(path, ignore_errors=True)


def _repair(old: Path) -> None:
    folder = projects.projects_root() / old.name.removeprefix(REPLACED).split(".")[0]
    if not _marker(old).exists():
        # Finished, or left by a version up to 1.17, which put back only what was missing
        whole = (old / projects.PROJECT_FILE).is_file()
        if (folder / projects.PROJECT_FILE).is_file() or not whole:
            jsonfile.retry(lambda: _delete(old))
            return
    log.warning("Putting the project %s back in place", folder.name)
    jsonfile.retry(lambda: place(old, folder, keep=True))
    _marker(old).unlink(missing_ok=True)
