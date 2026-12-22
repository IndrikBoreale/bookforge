from fastapi import APIRouter

from app.projects.models import Project
from app.variants import service
from app.variants.models import VariantCreate, VariantOverview

router = APIRouter(prefix="/api/projects/{slug}/variants", tags=["variants"])


@router.get("")
def list_variants(slug: str) -> VariantOverview:
    return service.overview(slug)


@router.post("", status_code=201)
def create_variant(slug: str, data: VariantCreate) -> Project:
    return service.create(slug, data)
