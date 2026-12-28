from fastapi import APIRouter

from app.overview import service
from app.overview.models import Overview

router = APIRouter(prefix="/api/projects/{slug}/overview", tags=["overview"])


@router.get("")
def get_overview(slug: str) -> Overview:
    """The next step of a book, what waits for the author, and its chapters."""
    return service.get(slug)
