from fastapi import APIRouter, BackgroundTasks

from app.learning import exemplars
from app.projects.models import Project
from app.variants import service
from app.variants.models import (
    AdoptedVariant,
    AdoptionPreview,
    DiscardedVariant,
    VariantComparison,
    VariantCreate,
    VariantOverview,
)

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


@router.post("/update")
def update_shared_chapters(slug: str) -> VariantOverview:
    """`slug` is the variant: takes the changed chapters before its branch from the original."""
    service.update(slug)
    return service.overview(slug)


@router.post("/discard")
def discard_variant(slug: str) -> DiscardedVariant:
    """`slug` is the variant: backs it up and deletes it."""
    return service.discard(slug)


@router.get("/adoption")
def preview_adoption(slug: str) -> AdoptionPreview:
    """`slug` is the variant: what adopting it would replace. Changes nothing."""
    return service.preview(slug)


@router.post("/adopt")
def adopt_variant(slug: str, background: BackgroundTasks) -> AdoptedVariant:
    """`slug` is the variant: its chapters replace the original's, then it is deleted."""
    result = service.adopt(slug)
    background.add_task(exemplars.refresh_safely, result.original, 0)
    return result
