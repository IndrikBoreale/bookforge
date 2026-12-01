from fastapi import APIRouter

from app.craft import service
from app.craft.service import CraftOverview

router = APIRouter(prefix="/api/projects/{slug}/chapters/{number}/craft", tags=["craft"])


@router.get("")
def get_craft(slug: str, number: int) -> CraftOverview:
    """Computed metrics (always fresh) plus the last editorial review, if any."""
    return service.overview(slug, number)


@router.post("/review")
def run_review(slug: str, number: int) -> CraftOverview:
    """Ask Claude for the editorial comment. Triggered by the author, never automatically."""
    return service.run_review(slug, number)
