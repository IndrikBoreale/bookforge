from fastapi import APIRouter

from app.jobs import service
from app.jobs.models import JobList

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("")
def list_jobs() -> JobList:
    """M27: every running background job across projects, plus the ones that just ended."""
    return service.list_jobs()
