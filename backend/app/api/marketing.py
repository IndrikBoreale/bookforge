from fastapi import APIRouter

from app.marketing import creative, service
from app.marketing.models import (
    CreativeRequest,
    GenerateRequest,
    MarketingOverview,
    MarketingUpdate,
)

router = APIRouter(prefix="/api/projects/{slug}/marketing", tags=["marketing"])


@router.get("")
def get_marketing(slug: str) -> MarketingOverview:
    return service.overview(slug)


@router.put("")
def save_marketing(slug: str, data: MarketingUpdate) -> MarketingOverview:
    return service.update(slug, data)


@router.post("/generate")
def generate(slug: str, data: GenerateRequest) -> MarketingOverview:
    return service.generate(slug, data.fields, data.feedback)


@router.post("/cover-brief")
def generate_cover_brief(slug: str, data: CreativeRequest) -> MarketingOverview:
    """Cover briefing by Claude; only on the author's request."""
    return creative.generate(slug, "cover_brief", data.feedback)


@router.post("/aplus")
def generate_aplus(slug: str, data: CreativeRequest) -> MarketingOverview:
    """A+ content modules by Claude; only on the author's request."""
    return creative.generate(slug, "aplus", data.feedback)
