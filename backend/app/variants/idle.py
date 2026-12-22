"""Updating and discarding a plot variant (M31) wait for the work that runs in its projects."""

import threading

from app.chapters import store as chapters
from app.errors import conflict
from app.generation import pipeline
from app.jobs import sources
from app.projects import store as projects

# One update or discarding at a time
LOCK = threading.Lock()


def require_idle(*slugs: str) -> None:
    """Refuses while a job runs or a chapter is being written in one of the projects."""
    for slug in slugs:
        writing = any((slug, c.number) in pipeline.BUSY for c in chapters.list_chapters(slug))
        if writing or sources.running(slug):
            raise conflict("variants.job_running", title=projects.get_project(slug).title)
