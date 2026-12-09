from fastapi import APIRouter

from app.content_notes import service
from app.content_notes.models import ContentNotes, ContentNotesUpdate
from app.jobs import runner
from app.jobs.runner import ServerJob

router = APIRouter(prefix="/api/projects/{slug}/content-notes", tags=["content-notes"])


@router.get("")
def get_notes(slug: str) -> ContentNotes:
    return service.overview(slug)


@router.put("")
def update_notes(slug: str, data: ContentNotesUpdate) -> ContentNotes:
    return service.update(slug, data)


@router.post("/job")
def start_job(slug: str) -> ServerJob:
    """Rates all chapters with a missing or stale rating, over the Batch API."""
    return service.start(slug)


@router.get("/job")
def get_job(slug: str) -> ServerJob | None:
    return runner.get("content_notes", slug)


@router.post("/job/cancel")
def cancel_job(slug: str) -> ServerJob:
    return runner.cancel("content_notes", slug)
