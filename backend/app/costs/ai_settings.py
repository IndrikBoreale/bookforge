"""Model and effort per call profile as the author sees and changes them (M32), on top of
`data/ai-profiles.json` (app/llm/overrides.py)."""

import re

from pydantic import BaseModel

from app.costs import pricing
from app.errors import bad_request
from app.llm import profiles
from app.llm.overrides import ProfileOverride, ProfileOverrides
from app.llm.request import Effort

# A mistake here reaches later chapters: what these calls write goes into later prompts
SPREADS = (
    "approval_analysis",
    "story_recap",
    "chapter_summary",
    "learning",
    "style_guideline",
)
# Declared, but no call uses it
HIDDEN = ("rewrite_passage",)
_MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}")
# What the API rejects, for the models known to reject it; the app always sends an effort
_NO_EFFORT = re.compile(r"claude-(3.*|haiku-4.*|(opus|sonnet)-4(-[015])?(-\d{8})?)")
_NO_XHIGH = re.compile(r"claude-(opus|sonnet)-4-6(-\d{8})?")
_UP_TO_HIGH = re.compile(r"claude-opus-4-5(-\d{8})?")


class ProfileSetting(BaseModel):
    profile: str
    shipped_model: str | None  # None: picked for each run
    shipped_effort: Effort
    override: ProfileOverride
    model: str | None  # In force
    effort: Effort
    known_price: bool
    spreads: bool


class AiSettings(BaseModel):
    profiles: list[ProfileSetting]
    models: list[str]  # Models with a known price, as suggestions


def view() -> AiSettings:
    table = pricing.get_pricing()
    stored = profiles.overrides().profiles
    found = []
    for name, declared in profiles.all_profiles().items():
        if name in HIDDEN:
            continue
        override = stored.get(name, ProfileOverride())
        per_run = declared.role is None
        model = None if per_run else profiles.model(name)
        found.append(
            ProfileSetting(
                profile=name,
                shipped_model=None if per_run else profiles.role_model(declared.role),
                shipped_effort=declared.effort,
                override=override,
                model=model,
                effort=profiles.effort(name),
                known_price=model is None or pricing.price_for(model, table)[1],
                spreads=name in SPREADS,
            )
        )
    return AiSettings(profiles=found, models=sorted(table.models))


def _check(name: str, override: ProfileOverride) -> None:
    declared = profiles.all_profiles()[name]
    if declared.role is None and (override.model or override.role):
        raise bad_request("costs.ai_model_per_run")
    if override.model and not _MODEL_ID.fullmatch(override.model):
        raise bad_request("costs.ai_model_invalid", model=override.model)
    if declared.role is None:
        return
    model = override.model or profiles.role_model(override.role or declared.role)
    effort = override.effort or declared.effort
    if _NO_EFFORT.fullmatch(model):
        raise bad_request("costs.ai_model_without_effort", model=model)
    if (effort == "xhigh" and _NO_XHIGH.fullmatch(model)) or (
        effort in ("xhigh", "max") and _UP_TO_HIGH.fullmatch(model)
    ):
        raise bad_request("costs.ai_effort_unsupported", model=model, effort=effort)


def save(changed: ProfileOverrides) -> AiSettings:
    """Replaces all settings. Only what differs from the stored ones is checked, so an entry
    written by hand never blocks changing another."""
    stored = profiles.overrides().profiles
    for name, override in changed.profiles.items():
        if name not in profiles.all_profiles():
            raise bad_request("costs.ai_unknown_profile", profile=name)
        if override != stored.get(name):
            _check(name, override)
    profiles.save_overrides(changed)
    return view()


def reset(name: str | None = None) -> AiSettings:
    """One profile back to the shipped value, or all."""
    kept = profiles.overrides().profiles if name else {}
    kept.pop(name, None)
    profiles.save_overrides(ProfileOverrides(profiles=kept))
    return view()
