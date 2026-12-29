"""Import of finished books as series volumes (chapters, summaries, Bible suggestions)."""

from fastapi import APIRouter, Form, UploadFile

from app.book_import import review, service
from app.book_import.models import ImportStatus
from app.book_import.review_models import ImportReview, ReviewDecision, ReviewResult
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


@router.get("/api/projects/{slug}/import/review")
def import_review(slug: str) -> ImportReview:
    return review.get(slug)


@router.post("/api/projects/{slug}/import/analyse")
def analyse_import(slug: str) -> ImportReview:
    """Claude merges the proposals of the whole book, in the background; costs money."""
    review.require_imported(slug)
    service.start_analysis(slug)
    return review.get(slug)


@router.post("/api/projects/{slug}/import/review/apply")
def apply_import_review(slug: str, data: ReviewDecision) -> ReviewResult:
    """Confirms the accepted proposals, deletes the rejected ones and fills the series Bible."""
    return review.apply(slug, data)
