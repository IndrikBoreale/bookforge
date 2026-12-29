"""Updating and discarding a plot variant (M31) wait for the work that runs in its projects."""

import threading

from app import hooks
from app.chapters import store as chapters
from app.errors import conflict
from app.generation import pipeline
from app.jobs import sources
from app.jobs.queue import service as queue
from app.projects import store as projects

# One update or discarding at a time
LOCK = threading.Lock()


def require_idle(*slugs: str) -> None:
    """Refuses while a job runs or waits in the queue, a chapter is being written or an approval
    still has steps to do in one of the projects."""
    for slug in slugs:
        writing = any((slug, c.number) in pipeline.BUSY for c in chapters.list_chapters(slug))
        if writing or queue.busy(slug) or sources.running(slug):
            raise conflict("variants.job_running", title=projects.get_project(slug).title)
        if numbers := hooks.following(slug):
            raise conflict(
                "variants.follow_up_running",
                title=projects.get_project(slug).title,
                numbers=", ".join(map(str, numbers)),
            )
