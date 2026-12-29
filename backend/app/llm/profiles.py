"""Call profiles: which Claude model role and effort each kind of call uses.

One table instead of `model=`/`effort=` literals spread over the services, so a cost or
quality change is one edit and the estimators (which read the same table) follow it. Each
feature declares its own rows in `app/<feature>/call_profiles.py`.
The model role names a setting `bookforge_model_<role>` in `app/config.py`; it is resolved
at call time, so `.env` and test overrides apply. Role `None` means the user picks the model
(beta reader runs); such a call passes its model and takes only the effort from here.
`data/ai-profiles.json` may change role, model and effort per profile (see overrides.py); every
function here already answers with that applied.
"""

import importlib
import importlib.util
import pkgutil
from dataclasses import dataclass
from typing import TypedDict

import app
from app.config import get_settings
from app.llm import overrides as stored
from app.llm.overrides import ProfileOverride, ProfileOverrides, Role
from app.llm.request import Effort

# From weak to strong, for an answer that was invalid (see stronger_model). `check` is not on it:
# it leads straight to `analysis`.
LADDER: tuple[Role, ...] = ("fast", "review", "analysis")


@dataclass(frozen=True)
class Profile:
    role: Role | None
    effort: Effort


class CallArgs(TypedDict):
    profile: str
    model: str
    effort: Effort


_profiles: dict[str, Profile] | None = None


def _collect() -> dict[str, Profile]:
    """Every feature declares its profiles in `app/<feature>/call_profiles.py` (a dict
    `PROFILES`); they are collected on first use, like the routers in `main.py`."""
    found: dict[str, Profile] = {}
    for package in sorted(m.name for m in pkgutil.iter_modules(app.__path__) if m.ispkg):
        name = f"app.{package}.call_profiles"
        if importlib.util.find_spec(name) is None:
            continue
        for key, profile in importlib.import_module(name).PROFILES.items():
            if key in found:
                raise ValueError(f"Call profile {key!r} is declared twice ({name})")
            found[key] = profile
    return found


def all_profiles() -> dict[str, Profile]:
    global _profiles
    if _profiles is None:
        _profiles = _collect()
    return _profiles


def __getattr__(name: str):
    # `profiles.PROFILES` stays readable as the collected table.
    if name == "PROFILES":
        return all_profiles()
    raise AttributeError(name)


def role_model(role: Role) -> str:
    return getattr(get_settings(), f"bookforge_model_{role}")


def overrides() -> ProfileOverrides:
    """The settings of `data/ai-profiles.json` that apply."""
    return read_overrides()[0]


def read_overrides() -> tuple[ProfileOverrides, bool]:
    """`overrides`, and whether `data/ai-profiles.json` also says something that does not apply.
    From one read, so a file locked for a moment is never taken for one without settings."""
    return stored.load(all_profiles())


def save_overrides(changed: ProfileOverrides) -> ProfileOverrides:
    """Replaces all settings; a profile without one is as declared. Raises ValueError for an
    unknown profile."""
    stored.save(changed, all_profiles())
    return overrides()


def _resolved(name: str) -> tuple[Profile, str | None]:
    """The profile with its override applied, and the model ID that one names."""
    declared = all_profiles()[name]
    override = overrides().profiles.get(name, ProfileOverride())
    profile = Profile(override.role or declared.role, override.effort or declared.effort)
    return profile, override.model


def _model(name: str, profile: Profile, named: str | None) -> str:
    if named:
        return named
    if profile.role is None:
        raise ValueError(f"Call profile {name!r} has no default model")
    return role_model(profile.role)


def model(name: str) -> str:
    """The configured model of a profile; raises for profiles whose model the user picks."""
    return _model(name, *_resolved(name))


def effort(name: str) -> Effort:
    return _resolved(name)[0].effort


def kwargs(name: str, chosen: str | None = None) -> CallArgs:
    """`profile`, `model` and `effort` for `llm.complete/complete_json/stream/batch_request`.
    chosen: a model the user picked, used instead of the profile's."""
    profile, named = _resolved(name)
    return {
        "profile": name,
        "model": chosen or _model(name, profile, named),
        "effort": profile.effort,
    }


def stronger_model(name: str, tried: str) -> str | None:
    """The model of the next stronger role after `tried` gave an invalid answer; None if `tried`
    already is a strongest one. A model that belongs to no role (picked by the user or named in
    an override) counts as the profile's role."""
    # `check` is weaker than the strongest roles even where the writer runs on its model
    if tried == role_model("analysis") or (
        tried == role_model("writer") and _resolved(name)[0].role != "check"
    ):
        return None
    role = next((r for r in LADDER if role_model(r) == tried), _resolved(name)[0].role)
    above = LADDER[LADDER.index(role) + 1 :] if role in LADDER else ()
    return next((role_model(r) for r in above if role_model(r) != tried), role_model("analysis"))
