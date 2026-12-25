"""Puts a finished project folder in the place of a project (import, adopting a plot variant).

Either the new project is there as a whole or the old one is. Windows refuses to move a folder
while a file in it is open, usually for a moment only, so every move is tried again briefly.

In `.restore/` meanwhile: `replaced-<slug>.<random>`, the old project, and next to it a file
`….running` until the replacement is finished. Only that file tells `recover` what to do, never
the state of the project folder: a request that still ran may have written into it."""

import errno
import logging
import shutil
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app import jsonfile
from app.backup.layout import _staging_root
from app.projects import store as projects

log = logging.getLogger(__name__)

REPLACED = "replaced-"
RUNNING = ".running"
# What `place` found and kept
DISPLACED = "displaced-"
# Work folders nobody needs once BookForge was stopped. Not `old-`: up to version 1.17 that was
# a project itself.
LEFTOVERS = ("export-*", "import-*", "stray-*")


def place(new: Path, folder: Path, *, keep: bool) -> None:
    """Moves `new` to `folder`. What is there, although nothing should be, goes: a request that
    saved while the place was empty makes the folder anew. With `keep` it stays in `.restore/`,
    because it may be all there is of something."""
    if folder.exists():
        aside = _staging_root() / f"{DISPLACED if keep else 'stray-'}{folder.name}.{_random()}"
        folder.replace(aside)
        if keep:
            log.warning("Kept what was in the place of %s in %s", folder.name, aside)
        else:
            shutil.rmtree(aside, ignore_errors=True)
    try:
        new.replace(folder)
    except OSError as exc:
        # Made anew just now: Windows calls that access denied, which `retry` waits for
        if exc.errno in (errno.ENOTEMPTY, errno.EEXIST):
            raise PermissionError(exc.errno, exc.strerror, str(folder)) from exc
        raise


def _random() -> str:
    return uuid.uuid4().hex


@contextmanager
def replacing(folder: Path, new: Path) -> Iterator[None]:
    """`new` is in the place of `folder`, if there is one, while the block runs. If a move or
    the block fails, everything is as before. An OSError of the moves is raised as it is."""
    old = _staging_root() / f"{REPLACED}{folder.name}.{_random()}"
    running = old.with_name(old.name + RUNNING)
    exists = folder.exists()
    if exists:
        running.touch()
        try:
            jsonfile.retry(lambda: folder.replace(old))
        except BaseException:
            running.unlink(missing_ok=True)
            raise
    try:
        jsonfile.retry(lambda: place(new, folder, keep=False))
        yield
        # From here on the new project is the valid one
        jsonfile.retry(lambda: running.unlink(missing_ok=True))
    except BaseException:
        try:
            if exists:
                jsonfile.retry(lambda: place(old, folder, keep=False))
                jsonfile.retry(lambda: running.unlink(missing_ok=True))
            elif folder.exists():
                jsonfile.retry(lambda: folder.replace(new))
        except OSError as exc:
            # `recover` does it at the next start
            raise RuntimeError(f"{folder.name} could not be put back, see {old}") from exc
        raise
    shutil.rmtree(old, ignore_errors=True)


def recover() -> None:
    """At the start: BookForge was stopped while a project was being replaced."""
    root = _staging_root()
    for old in sorted(root.glob(f"{REPLACED}*")):
        try:
            if old.is_dir():
                _repair(old)
        except OSError:
            log.exception("Could not put %s back in place", old)
    for running in root.glob(f"{REPLACED}*{RUNNING}"):
        if not running.with_name(running.name.removesuffix(RUNNING)).exists():
            running.unlink(missing_ok=True)
    for pattern in LEFTOVERS:
        for path in root.glob(pattern):
            shutil.rmtree(path, ignore_errors=True)


def _repair(old: Path) -> None:
    folder = projects.projects_root() / old.name.removeprefix(REPLACED).split(".")[0]
    running = old.with_name(old.name + RUNNING)
    if not running.exists() and (folder / projects.PROJECT_FILE).is_file():
        shutil.rmtree(old, ignore_errors=True)  # finished
        return
    log.warning("Putting the project %s back in place", folder.name)
    jsonfile.retry(lambda: place(old, folder, keep=True))
