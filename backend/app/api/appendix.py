from fastapi import APIRouter

from app.appendix import service
from app.appendix.models import Appendix, AppendixUpdate

router = APIRouter(prefix="/api/projects/{slug}/appendix", tags=["appendix"])


@router.get("")
def get_appendix(slug: str) -> Appendix:
    return service.get_appendix(slug)


@router.put("")
def update_appendix(slug: str, data: AppendixUpdate) -> Appendix:
    return service.update_appendix(slug, data)


@router.post("/generate")
def generate(slug: str) -> Appendix:
    """Spoiler-free texts by Claude; only on the author's explicit request."""
    return service.generate(slug)
