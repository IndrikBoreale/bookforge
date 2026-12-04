from typing import Literal

from fastapi import APIRouter, Response

from app.learning import service
from app.learning.models import LearnedRule, LearningRun, RuleCreate, RuleUpdate
from app.projects.models import Genre

router = APIRouter(prefix="/api/learning", tags=["learning"])


@router.get("/rules")
def list_rules(
    language: Literal["de", "en"] | None = None,
    status: Literal["proposed", "active", "rejected"] | None = None,
    genre: Genre | None = None,
) -> list[LearnedRule]:
    return service.list_rules(language, status, genre)


@router.post("/rules", status_code=201)
def create_rule(data: RuleCreate) -> LearnedRule:
    return service.create_rule(data)


@router.patch("/rules/{rule_id}")
def update_rule(rule_id: int, data: RuleUpdate) -> LearnedRule:
    return service.update_rule(rule_id, data)


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(rule_id: int) -> Response:
    service.delete_rule(rule_id)
    return Response(status_code=204)


@router.get("/runs")
def runs() -> list[LearningRun]:
    return service.list_runs()


@router.post("/projects/{slug}/chapters/{number}")
def learn_now(slug: str, number: int) -> LearningRun:
    """Learn manually from a chapter, e.g. for chapters that are already approved."""
    return service.learn_from_chapter(slug, number)
