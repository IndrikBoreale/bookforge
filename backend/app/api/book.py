from typing import Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.book import review
from app.errors import AppError
from app.export import book as export
from app.export import preflight, print_pdf
from app.jobs import runner, server
from app.jobs.runner import ServerJob

router = APIRouter(prefix="/api/projects/{slug}/book", tags=["book"])

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "epub": "application/epub+zip",
    "md": "text/markdown; charset=utf-8",
    "pdf": "application/pdf",
}


class ReviewRequest(BaseModel):
    continuity: bool = True
    # Logic check over the Batch API: half the price, may take hours (background job only)
    batch: bool = False


@router.get("/review")
def get_review(slug: str) -> review.BookReport | None:
    return review.latest(slug)


@router.post("/review")
def run_review(slug: str, data: ReviewRequest) -> review.BookReport:
    return review.run_review(slug, with_continuity=data.continuity)


@router.post("/review/job")
def start_review_job(slug: str, data: ReviewRequest) -> ServerJob:
    """M27: the review as a background job with progress; the report is stored as before."""
    return server.start_book_review(slug, data.continuity, data.batch)


@router.get("/review/job")
def review_job(slug: str) -> ServerJob | None:
    return runner.get("book_review", slug)


@router.post("/review/job/cancel")
def cancel_review_job(slug: str) -> ServerJob:
    return runner.cancel("book_review", slug)


def _review_count(slug: str) -> int | None:
    report = review.latest(slug)
    return report.issue_count if report else None


@router.get("/preflight")
def get_preflight(slug: str) -> preflight.Preflight:
    result, _ = preflight.run(slug, _review_count(slug))
    return result


@router.post("/export/{fmt}")
def export_book(slug: str, fmt: Literal["docx", "epub", "md", "pdf"]) -> FileResponse:
    result, book = preflight.run(slug, _review_count(slug))
    if not result.ok:
        raise AppError(400, "export.blocked", items=[i.model_dump() for i in result.items])
    path = export.export_path(slug, fmt)
    if fmt == "docx":
        export.build_docx(book, path)
    elif fmt == "pdf":
        # Paperback for KDP Print, typeset locally (feature 1)
        print_pdf.build(book, path)
    elif fmt == "epub":
        try:
            export.build_epub(book, path)
        except OSError:
            raise AppError(500, "export.pandoc_missing") from None
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Always LF, even on Windows (otherwise write_text converts to CRLF).
        path.write_text(export.build_markdown(book), "utf-8", newline="\n")
    return FileResponse(path, media_type=MEDIA_TYPES[fmt], filename=path.name)


@router.get("/print")
def get_print_info(slug: str) -> print_pdf.PrintInfo | None:
    """Page count, spine width and warnings of the last paperback export."""
    return print_pdf.last_info(slug)
