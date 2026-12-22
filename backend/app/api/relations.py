from fastapi import APIRouter, Response

from app.relations import service, store
from app.relations.models import Relation, RelationInput, RelationOverview, RelationUpdate

router = APIRouter(prefix="/api/projects/{slug}/relations", tags=["relations"])


@router.get("")
def overview(slug: str) -> RelationOverview:
    return service.overview(slug)


@router.post("", status_code=201)
def create(slug: str, data: RelationInput) -> Relation:
    return store.create(slug, data)


@router.post("/suggest")
def suggest(slug: str) -> RelationOverview:
    """Proposals for the whole book by Claude; only on the author's request."""
    return service.suggest(slug)


@router.patch("/{relation_id}")
def update(slug: str, relation_id: int, data: RelationUpdate) -> Relation:
    return store.update(slug, relation_id, data)


@router.delete("/{relation_id}", status_code=204)
def delete(slug: str, relation_id: int) -> Response:
    store.delete(slug, relation_id)
    return Response(status_code=204)
