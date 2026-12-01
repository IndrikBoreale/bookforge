from fastapi import APIRouter

from app.marketing import service
from app.marketing.models import GenerateRequest, MarketingOverview, MarketingUpdate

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
