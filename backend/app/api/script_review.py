from fastapi import APIRouter

from app.script_review import service
from app.script_review.models import AdoptRequest, AdoptResult, ResolveRequest, ScriptReview

router = APIRouter(prefix="/api/projects/{slug}/script-review", tags=["script-review"])


@router.get("")
def get_review(slug: str) -> ScriptReview:
    return service.get_review(slug)


@router.post("/analyze")
def analyze(slug: str) -> ScriptReview:
    return service.analyze(slug)


@router.post("/contradictions/{contradiction_id}/resolve")
def resolve(slug: str, contradiction_id: str, data: ResolveRequest) -> ScriptReview:
    return service.resolve(slug, contradiction_id, data.resolution)


@router.post("/contradictions/{contradiction_id}/dismiss")
def dismiss(slug: str, contradiction_id: str) -> ScriptReview:
    return service.dismiss(slug, contradiction_id)


@router.post("/contradictions/{contradiction_id}/reopen")
def reopen(slug: str, contradiction_id: str) -> ScriptReview:
    return service.reopen(slug, contradiction_id)


@router.delete("/decisions/{decision_id}")
def delete_decision(slug: str, decision_id: str) -> ScriptReview:
    return service.delete_decision(slug, decision_id)


@router.post("/entities")
def adopt_entities(slug: str, data: AdoptRequest) -> AdoptResult:
    return service.adopt_entities(slug, data.names)
