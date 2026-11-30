from typing import Literal

from fastapi import APIRouter
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.book import review
from app.errors import AppError
from app.export import book as export
from app.export import preflight

router = APIRouter(prefix="/api/projects/{slug}/book", tags=["book"])

MEDIA_TYPES = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "epub": "application/epub+zip",
    "md": "text/markdown; charset=utf-8",
}


class ReviewRequest(BaseModel):
    continuity: bool = True


@router.get("/review")
def get_review(slug: str) -> review.BookReport | None:
    return review.latest(slug)


@router.post("/review")
def run_review(slug: str, data: ReviewRequest) -> review.BookReport:
    return review.run_review(slug, with_continuity=data.continuity)


def _review_count(slug: str) -> int | None:
    report = review.latest(slug)
    return report.issue_count if report else None


@router.get("/preflight")
def get_preflight(slug: str) -> preflight.Preflight:
    result, _ = preflight.run(slug, _review_count(slug))
    return result


@router.post("/export/{fmt}")
def export_book(slug: str, fmt: Literal["docx", "epub", "md"]) -> FileResponse:
    result, book = preflight.run(slug, _review_count(slug))
    if not result.ok:
        raise AppError(400, "export.blocked", items=[i.model_dump() for i in result.items])
    path = export.export_path(slug, fmt)
    if fmt == "docx":
        export.build_docx(book, path)
    elif fmt == "epub":
        try:
            export.build_epub(book, path)
        except OSError:
            raise AppError(500, "export.pandoc_missing") from None
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Immer LF, auch unter Windows (sonst wandelt write_text in CRLF um).
        path.write_text(export.build_markdown(book), "utf-8", newline="\n")
    return FileResponse(path, media_type=MEDIA_TYPES[fmt], filename=path.name)
