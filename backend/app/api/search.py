from fastapi import APIRouter

from app.search import service
from app.search.models import (
    RenameRequest,
    RenameResult,
    ReplaceRequest,
    ReplaceResult,
    SearchQuery,
    SearchResult,
)

router = APIRouter(prefix="/api/projects/{slug}", tags=["search"])


@router.post("/search")
def search(slug: str, data: SearchQuery) -> SearchResult:
    return service.search(slug, data)


@router.post("/search/replace")
def replace(slug: str, data: ReplaceRequest) -> ReplaceResult:
    return service.replace(slug, data)


@router.post("/bible/{entity_id}/rename")
def rename(slug: str, entity_id: int, data: RenameRequest) -> RenameResult:
    return service.rename_entity(slug, entity_id, data)
