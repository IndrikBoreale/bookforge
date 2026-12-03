"""Import of finished books as series volumes (chapters, summaries, Bible suggestions)."""

from fastapi import APIRouter, BackgroundTasks, Form, UploadFile

from app.book_import import service
from app.book_import.models import ImportStatus
from app.projects import store as projects
from app.projects.models import Project

router = APIRouter(tags=["book_import"])


def _schedule(slug: str, background: BackgroundTasks) -> None:
    if service.claim(slug):
        background.add_task(service.process, slug)


@router.post("/api/series/{slug}/volumes/import", status_code=201)
def import_volume(
    slug: str, file: UploadFile, background: BackgroundTasks, title: str = Form("")
) -> Project:
    project = service.import_volume(slug, file.filename or "", file.file.read(), title)
    _schedule(project.slug, background)
    return project


@router.get("/api/projects/{slug}/import")
def import_status(slug: str) -> ImportStatus:
    projects.get_project(slug)
    return service.status(slug)


@router.post("/api/projects/{slug}/import/resume")
def resume_import(slug: str, background: BackgroundTasks) -> ImportStatus:
    projects.get_project(slug)
    _schedule(slug, background)
    return service.status(slug)
