"""Three ready sets of overrides for model and effort (M32). A preset replaces all stored
overrides; what each profile is shipped with stays in its `call_profiles.py`."""

from typing import Literal

from app.llm.overrides import ProfileOverride, ProfileOverrides

Preset = Literal["balanced", "best", "economical"]

PRESETS: dict[Preset, dict[str, ProfileOverride]] = {
    # The shipped values
    "balanced": {},
    # Model and effort of before M32, by role, so that .env settings still count
    "best": {
        "craft": ProfileOverride(role="analysis", effort="medium"),
        "entity_extraction": ProfileOverride(role="review", effort="low"),
        "timeline_check": ProfileOverride(role="analysis", effort="medium"),
    },
    # Less thinking for the writing. Its quality has not been compared (docs/features/costs.md).
    "economical": {
        name: ProfileOverride(effort="medium")
        for name in ("draft", "autopilot_draft", "passage_variant")
    },
}


def matching(stored: ProfileOverrides) -> Preset | None:
    """The preset the stored overrides are exactly; None: the author's own settings."""
    return next((name for name, kept in PRESETS.items() if kept == stored.profiles), None)


def overrides(preset: Preset) -> ProfileOverrides:
    return ProfileOverrides(profiles=dict(PRESETS[preset]))
