"""Import of finished books as series volumes (chapters, summaries, Bible suggestions)."""

from fastapi import APIRouter, Form, UploadFile

from app.book_import import service
from app.book_import.models import ImportStatus
from app.projects import store as projects
from app.projects.models import Project

router = APIRouter(tags=["book_import"])


@router.post("/api/series/{slug}/volumes/import", status_code=201)
def import_volume(slug: str, file: UploadFile, title: str = Form("")) -> Project:
    project = service.import_volume(slug, file.filename or "", file.file.read(), title)
    service.start(project.slug)
    return project


@router.get("/api/projects/{slug}/import")
def import_status(slug: str) -> ImportStatus:
    projects.get_project(slug)
    return service.status(slug)


@router.post("/api/projects/{slug}/import/resume")
def resume_import(slug: str) -> ImportStatus:
    """Starts the processing again; while it still runs this only returns the status."""
    projects.get_project(slug)
    service.start(slug)
    return service.status(slug)
