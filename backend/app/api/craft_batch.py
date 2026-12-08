from fastapi import APIRouter

from app.craft import batch  # noqa: F401  registers the craft_batch estimate
from app.jobs import runner, server
from app.jobs.runner import ServerJob

router = APIRouter(prefix="/api/projects/{slug}/craft", tags=["craft"])


@router.post("/job")
def start_job(slug: str) -> ServerJob:
    """Craft reviews of all chapters with a missing or stale review, over the Batch API."""
    return server.start_craft_reviews(slug)


@router.get("/job")
def get_job(slug: str) -> ServerJob | None:
    return runner.get("craft_reviews", slug)


@router.post("/job/cancel")
def cancel_job(slug: str) -> ServerJob:
    return runner.cancel("craft_reviews", slug)
