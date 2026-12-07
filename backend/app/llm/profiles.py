"""Call profiles: which Claude model role and effort each kind of call uses.

One table instead of `model=`/`effort=` literals spread over the services, so a cost or
quality change is one edit and the estimators (which read the same table) follow it. Each
feature declares its own rows in `app/<feature>/call_profiles.py`.
The model role names a setting `bookforge_model_<role>` in `app/config.py`; it is resolved
at call time, so `.env` and test overrides apply. Role `None` means the user picks the model
(beta reader runs); such a call passes its model and takes only the effort from here.
"""

import importlib
import importlib.util
import pkgutil
from dataclasses import dataclass
from typing import Literal, TypedDict

import app
from app.config import get_settings
from app.llm.client import Effort

Role = Literal["writer", "analysis", "review", "fast"]


@dataclass(frozen=True)
class Profile:
    role: Role | None
    effort: Effort


class CallArgs(TypedDict):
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


def model(name: str) -> str:
    """The configured model of a profile; raises for profiles whose model the user picks."""
    role = all_profiles()[name].role
    if role is None:
        raise ValueError(f"Call profile {name!r} has no default model")
    return role_model(role)


def effort(name: str) -> Effort:
    return all_profiles()[name].effort


def kwargs(name: str, chosen: str | None = None) -> CallArgs:
    """`model` and `effort` for `llm.complete/complete_json/stream/batch_request`.
    chosen: a model the user picked, used instead of the profile's default."""
    return {"model": chosen or model(name), "effort": effort(name)}
