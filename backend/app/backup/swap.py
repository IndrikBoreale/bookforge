"""Puts a finished project folder in the place of a project (import, adopting a plot variant).

Either the new project is there as a whole or the old one is. Windows refuses to move a folder
while a file in it is open, usually for a moment only, so every move is tried again briefly."""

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

# The old project while the new one takes its place: `<prefix><slug>.<random>`
REPLACED = "replaced-"


def _place(new: Path, folder: Path) -> None:
    """A request that saved while the place was empty has made the folder anew: that goes."""
    if folder.exists():
        stray = _staging_root() / f"stray-{uuid.uuid4().hex}"
        folder.replace(stray)
        shutil.rmtree(stray, ignore_errors=True)
    new.replace(folder)


@contextmanager
def replacing(folder: Path, new: Path) -> Iterator[None]:
    """`new` is in the place of `folder`, if there is one, while the block runs. If a move or
    the block fails, everything is as before. An OSError of the moves is raised as it is."""
    old = _staging_root() / f"{REPLACED}{folder.name}.{uuid.uuid4().hex}"
    exists = folder.exists()
    if exists:
        jsonfile.retry(lambda: folder.replace(old))
    try:
        jsonfile.retry(lambda: _place(new, folder))
        yield
    except BaseException:
        try:
            if exists:
                jsonfile.retry(lambda: _place(old, folder))
            elif folder.exists():
                jsonfile.retry(lambda: folder.replace(new))
        except OSError as exc:
            raise RuntimeError(f"{folder.name} could not be put back, see {old}") from exc
        raise
    shutil.rmtree(old, ignore_errors=True)


def recover() -> None:
    """At the start: BookForge was stopped while a project was being replaced."""
    for old in _staging_root().glob(f"{REPLACED}*"):
        folder = projects.projects_root() / old.name.removeprefix(REPLACED).split(".")[0]
        if (folder / projects.PROJECT_FILE).is_file():
            shutil.rmtree(old, ignore_errors=True)
        else:
            log.warning("Putting the project %s back in place", folder.name)
            _place(old, folder)
