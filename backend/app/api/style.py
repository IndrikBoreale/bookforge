from fastapi import APIRouter, Query

from app.projects.models import StyleProfile
from app.projects.store import get_project
from app.style import profile
from app.style.passages import search

router = APIRouter(prefix="/api/projects/{slug}/style", tags=["style"])


@router.get("")
def get_style(slug: str) -> profile.StyleOverview:
    return profile.overview(slug)


@router.put("")
def save_style(slug: str, data: StyleProfile) -> profile.StyleOverview:
    return profile.save_profile(slug, data)


@router.post("/apply-suggestion")
def apply_suggestion(slug: str) -> profile.StyleOverview:
    return profile.apply_suggestion(slug)


@router.post("/guideline")
def generate_guideline(slug: str) -> profile.StyleOverview:
    return profile.generate_guideline(slug)


@router.get("/examples")
def examples(
    slug: str, q: str = Query(min_length=2), limit: int = Query(5, ge=1, le=20)
) -> list[dict]:
    item_ids = [s.item_id for s in get_project(slug).style_profile.sources]
    return search(q, item_ids, limit)
