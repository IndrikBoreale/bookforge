"""Model and effort per call profile as the author sees and changes them (M32), on top of
`data/ai-profiles.json` (app/llm/overrides.py)."""

import re
import threading

from pydantic import BaseModel

from app.costs import limits, presets, pricing
from app.errors import bad_request, conflict
from app.llm import profiles
from app.llm.overrides import ProfileOverride, ProfileOverrides
from app.llm.request import Effort

# A mistake here reaches later chapters: what these calls write goes into later prompts or into
# the plan of the book
SPREADS = (
    "approval_analysis",
    "story_recap",
    "chapter_summary",
    "learning",
    "style_guideline",
    "series_recap",
    "translation_glossary",
    "outline_generate",
    "entity_extraction",
    "import_consolidate",
)
_MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}")
# What the API rejects, for the models known to reject it; the app always sends an effort
_NO_EFFORT = re.compile(r"claude-(3.*|haiku-4.*|(opus-4(-[01])?|sonnet-4(-[05])?)(-\d{8})?)")
_NO_XHIGH = re.compile(r"claude-((opus|sonnet)-4-6(-\d{8})?|mythos-preview)")
_UP_TO_HIGH = re.compile(r"claude-opus-4-5(-\d{8})?")


# One change at a time: a save reads the file, merges and writes it
_saving = threading.Lock()


class Problem(BaseModel):
    code: str
    params: dict[str, str | int]


class ProfileSetting(BaseModel):
    profile: str
    shipped_model: str | None  # None: picked for each run
    shipped_effort: Effort
    override: ProfileOverride
    model: str | None  # In force
    effort: Effort
    known_price: bool
    spreads: bool
    problem: Problem | None  # Why model and effort do not go together


class AiSettings(BaseModel):
    profiles: list[ProfileSetting]
    models: list[str]  # Models with a known price, as suggestions
    preset: presets.Preset | None  # None: the author's own settings
    ignored: bool  # A part of the file does not apply; the next change would drop it


def view() -> AiSettings:
    table = pricing.get_pricing()
    loaded, ignored = profiles.read_overrides()
    stored = loaded.profiles
    found = []
    for name, declared in profiles.all_profiles().items():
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
                problem=_problem(name, override),
            )
        )
    usable = [m for m in sorted(table.models) if not _NO_EFFORT.fullmatch(m)]
    return AiSettings(
        profiles=found,
        models=usable,
        preset=_preset(loaded, ignored),
        ignored=ignored,
    )


def _preset(loaded: ProfileOverrides, ignored: bool) -> presets.Preset | None:
    """The preset in force; None also if the file says more than applies."""
    return None if ignored else presets.matching(loaded)


def _problem(name: str, override: ProfileOverride) -> Problem | None:
    """What would fail or be cut with these settings."""
    declared = profiles.all_profiles()[name]
    per_run = declared.role is None
    effort = override.effort or declared.effort
    model = override.model or (
        None if per_run else profiles.role_model(override.role or declared.role)
    )

    def found(code: str, **params: str | int) -> Problem:
        return Problem(code=f"costs.{code}", params={"profile": name, **params})

    if per_run and (override.model or override.role):
        return found("ai_model_per_run")
    if override.model and not _MODEL_ID.fullmatch(override.model):
        return found("ai_model_invalid", model=override.model)
    if not limits.carries(name, effort, declared.effort):
        return found("ai_effort_over_limit", effort=effort, limit=limits.limit(name))
    if model is None:
        return None
    if _NO_EFFORT.fullmatch(model):
        return found("ai_model_without_effort", model=model)
    if (effort == "xhigh" and _NO_XHIGH.fullmatch(model)) or (
        effort in ("xhigh", "max") and _UP_TO_HIGH.fullmatch(model)
    ):
        return found("ai_effort_unsupported", model=model, effort=effort)
    return None


def _keep_ignored(ignored: bool, replace_own: bool) -> None:
    """Every change rewrites the file from what applies, so what does not (a mistake made by hand)
    would be gone."""
    if ignored and not replace_own:
        raise conflict("costs.ai_own_settings")


def save(changes: ProfileOverrides, replace_own: bool = False) -> AiSettings:
    """Merges the given fields into the stored settings (a field set to null is cleared), so two
    pages never undo each other's changes. Only changed functions are checked, so an entry
    written by hand never blocks changing another."""
    with _saving:
        loaded, ignored = profiles.read_overrides()
        kept = dict(loaded.profiles)
        for name, change in changes.profiles.items():
            if name not in profiles.all_profiles():
                raise bad_request("costs.ai_unknown_profile", profile=name)
            before = kept.get(name, ProfileOverride())
            after = before.model_copy(update=change.model_dump(exclude_unset=True))
            if after != before and (problem := _problem(name, after)):
                # i18n-codes: costs.ai_model_per_run costs.ai_model_invalid
                # i18n-codes: costs.ai_effort_over_limit costs.ai_model_without_effort
                # i18n-codes: costs.ai_effort_unsupported
                raise bad_request(problem.code, **problem.params)
            kept[name] = after
        _keep_ignored(ignored, replace_own)
        profiles.save_overrides(ProfileOverrides(profiles=kept))
    return view()


def reset(name: str | None = None, replace_own: bool = False) -> AiSettings:
    """One profile back to the shipped value, or all."""
    with _saving:
        loaded, ignored = profiles.read_overrides()
        _keep_ignored(ignored, replace_own)
        kept = loaded.profiles if name else {}
        kept.pop(name, None)
        profiles.save_overrides(ProfileOverrides(profiles=kept))
    return view()


def choose(preset: presets.Preset, replace_own: bool = False) -> AiSettings:
    """Replaces all stored overrides with those of the preset; own settings only with consent,
    checked here because a page may be out of date."""
    with _saving:
        if not replace_own and _preset(*profiles.read_overrides()) is None:
            raise conflict("costs.ai_own_settings")
        profiles.save_overrides(presets.overrides(preset))
    return view()
