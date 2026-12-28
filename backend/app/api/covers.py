from typing import Literal

from fastapi import APIRouter, Response, UploadFile

from app.errors import not_found
from app.projects import covers
from app.projects import store as projects
from app.projects.covers import CoverInfo
from app.projects.models import Project

router = APIRouter(prefix="/api/projects/{slug}/cover", tags=["covers"])


@router.post("")
def upload_cover(slug: str, file: UploadFile) -> Project:
    """Sets or replaces the cover: JPEG or PNG, checked by content."""
    covers.save(slug, file.file.read(covers.MAX_BYTES + 1))
    return projects.get_project(slug)


@router.delete("")
def remove_cover(slug: str) -> Project:
    covers.remove(slug)
    return projects.get_project(slug)


@router.get("/info")
def get_cover_info(slug: str) -> CoverInfo | None:
    return covers.info(slug)


@router.get("", response_class=Response)
def get_cover(slug: str, size: Literal["full", "small"] = "full", v: str = "") -> Response:
    """The picture. `v` is the project's `cover` value: the browser may keep that one for good."""
    current = projects.cover_version(projects.project_dir(slug))
    if size == "small":
        content, media_type = covers.small(slug), "image/jpeg"
    else:
        cover = covers.load(slug)
        content, media_type = (cover.content, cover.media_type) if cover else (None, "")
    if content is None:
        raise not_found("covers.not_found")
    keep = "private, max-age=31536000, immutable" if v and v == current else "no-cache"
    headers = {"Cache-Control": keep, "X-Content-Type-Options": "nosniff"}
    return Response(content, media_type=media_type, headers=headers)
