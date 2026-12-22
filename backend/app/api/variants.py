from fastapi import APIRouter

from app.projects.models import Project
from app.variants import service
from app.variants.models import VariantComparison, VariantCreate, VariantOverview

router = APIRouter(prefix="/api/projects/{slug}/variants", tags=["variants"])


@router.get("")
def list_variants(slug: str) -> VariantOverview:
    return service.overview(slug)


@router.get("/comparison")
def compare_with_original(slug: str) -> VariantComparison:
    """`slug` is the variant."""
    return service.comparison(slug)


@router.post("", status_code=201)
def create_variant(slug: str, data: VariantCreate) -> Project:
    return service.create(slug, data)
