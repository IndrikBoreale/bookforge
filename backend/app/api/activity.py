from typing import Annotated

from fastapi import APIRouter, Query

from app.activity import service
from app.activity.models import ActivityEvent

router = APIRouter(prefix="/api", tags=["activity"])

Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("/activity")
def all_activity(limit: Limit = 20) -> list[ActivityEvent]:
    """Newest events of all projects (dashboard)."""
    return service.for_all(limit)


@router.get("/projects/{slug}/activity")
def project_activity(slug: str, limit: Limit = 20) -> list[ActivityEvent]:
    return service.for_project(slug, limit)
