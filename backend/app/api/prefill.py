"""Suggested book info after an import or script upload, accepted by the author."""

from fastapi import APIRouter, Response

from app.prefill import service
from app.prefill.models import PrefillAccept, PrefillSuggestions
from app.projects.models import Project

router = APIRouter(prefix="/api/projects", tags=["prefill"])


@router.get("/{slug}/prefill")
def get_suggestions(slug: str) -> PrefillSuggestions | None:
    return service.get(slug)


@router.post("/{slug}/prefill/accept")
def accept_suggestions(slug: str, data: PrefillAccept) -> Project:
    return service.accept(slug, data.fields)


@router.delete("/{slug}/prefill", status_code=204)
def dismiss_suggestions(slug: str) -> Response:
    service.dismiss(slug)
    return Response(status_code=204)
