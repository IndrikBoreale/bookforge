from datetime import datetime

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from app.costs import (
    ai_settings,
    calibration,
    insight,
    presets,
    price_fetch,
    pricing,
    tracker,
)
from app.costs import estimate as estimates
from app.llm.overrides import ProfileOverrides
from app.outlook import projection
from app.projects import store as projects

router = APIRouter(tags=["costs"])


class BudgetUpdate(BaseModel):
    limit_usd: float | None = Field(default=None, ge=0)


class PresetChoice(BaseModel):
    preset: presets.Preset
    replace_own: bool = False  # The author agreed to lose their own settings


class ProfileChanges(ProfileOverrides):
    replace_own: bool = False  # The author agreed to lose what is ignored in the file


class OverallInsight(BaseModel):
    by_profile: list[insight.ProfileUsage]
    calibration: calibration.Calibration


class ProjectInsight(OverallInsight):
    projection: projection.Projection
    unusual: list[insight.UnusualCall]
    unread: list[insight.UnreadCache]


@router.get("/api/costs")
def overall(since: datetime | None = None) -> tracker.OverallUsage:
    """since: only calls from this moment on (e.g. the start of the month)."""
    return tracker.overall_usage(since)


@router.get("/api/costs/insight")
def overall_insight() -> OverallInsight:
    return OverallInsight(
        by_profile=insight.by_profile(), calibration=calibration.chars_per_token()
    )


@router.get("/api/costs/ai-profiles")
def get_ai_profiles() -> ai_settings.AiSettings:
    return ai_settings.view()


@router.put("/api/costs/ai-preset")
def choose_ai_preset(data: PresetChoice) -> ai_settings.AiSettings:
    return ai_settings.choose(data.preset, data.replace_own)


@router.patch("/api/costs/ai-profiles")
def save_ai_profiles(data: ProfileChanges) -> ai_settings.AiSettings:
    return ai_settings.save(data, data.replace_own)


@router.delete("/api/costs/ai-profiles")
def reset_ai_profiles(replace_own: bool = False) -> ai_settings.AiSettings:
    return ai_settings.reset(replace_own=replace_own)


@router.delete("/api/costs/ai-profiles/{profile}")
def reset_ai_profile(profile: str, replace_own: bool = False) -> ai_settings.AiSettings:
    return ai_settings.reset(profile, replace_own)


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


@router.get("/api/projects/{slug}/costs/insight")
def project_insight(slug: str) -> ProjectInsight:
    projects.get_project(slug)
    usage = tracker.project_usage(slug)
    # As in the totals: a book includes its plot variants
    where = "WHERE book = ?" if projects.book_of(slug) == slug else "WHERE project = ?"
    return ProjectInsight(
        by_profile=insight.by_profile(where, (slug,)),
        calibration=calibration.chars_per_token(project=slug),
        projection=projection.project(slug, usage.total.cost_usd),
        unusual=insight.unusual_calls(where, (slug,), slug),
        unread=insight.unread_caches(where, (slug,), slug),
    )


@router.put("/api/projects/{slug}/costs/budget")
def set_budget(slug: str, data: BudgetUpdate) -> tracker.Budget:
    projects.get_project(slug)
    return tracker.set_budget(slug, data.limit_usd)  # 0 blocks every call; null removes it


@router.get("/api/projects/{slug}/costs/estimate")
def estimate(
    slug: str, action: estimates.Action, chapter: int | None = Query(None, ge=1)
) -> estimates.Estimate:
    return estimates.estimate(slug, action, chapter)
