"""Reading a volume for the series page (M33)."""

import logging
import sqlite3

from app.chapters import store as chapters
from app.chapters.models import Chapter
from app.projects import store as projects
from app.projects.models import Project
from app.series import store

log = logging.getLogger(__name__)


def open_volume(volume: str) -> tuple[Project, list[Chapter]] | None:
    """What the page shows of a volume; None if it is not here or cannot be read. One that cannot be
    read must not hide the other volumes; what changes the series still fails with it."""
    try:
        project = store.volume_here(volume)
        return project and (project, chapters.list_chapters(volume))
    except (*projects.UNREADABLE, sqlite3.DatabaseError):
        log.exception("Volume %s cannot be read", volume)
        return None
