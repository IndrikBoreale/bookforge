from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.costs import estimate as estimates
from app.costs import price_fetch, pricing, tracker
from app.projects import store as projects

router = APIRouter(tags=["costs"])


class BudgetUpdate(BaseModel):
    limit_usd: float | None = Field(default=None, ge=0)


@router.get("/api/costs")
def overall(since: datetime | None = None) -> tracker.OverallUsage:
    """since: only calls from this moment on (e.g. the start of the month)."""
    return tracker.overall_usage(since)


@router.get("/api/costs/pricing")
def get_pricing() -> pricing.Pricing:
    return pricing.get_pricing()


@router.put("/api/costs/pricing")
def save_pricing(data: pricing.Pricing) -> pricing.Pricing:
    return pricing.save_pricing(data)


@router.post("/api/costs/pricing/refresh")
def refresh_pricing() -> price_fetch.PriceUpdate:
    return price_fetch.update_from_web()


@router.delete("/api/costs/pricing")
def reset_pricing() -> pricing.Pricing:
    return pricing.reset_pricing()


@router.get("/api/projects/{slug}/costs")
def project_costs(slug: str) -> tracker.ProjectUsage:
    projects.get_project(slug)  # 404 for unknown projects
    return tracker.project_usage(slug)


@router.put("/api/projects/{slug}/costs/budget")
def set_budget(slug: str, data: BudgetUpdate) -> tracker.Budget:
    projects.get_project(slug)
    return tracker.set_budget(slug, data.limit_usd)  # 0 blocks every call; null removes it


@router.get("/api/projects/{slug}/costs/estimate")
def estimate(
    slug: str, action: estimates.Action, chapter: int | None = Query(None, ge=1)
) -> estimates.Estimate:
    return estimates.estimate(slug, action, chapter)
