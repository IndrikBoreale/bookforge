"""Model and effort per call profile, chosen on this computer (`data/ai-profiles.json`):

    {"profiles": {"clarify": {"role": "review", "effort": "low"},
                  "craft": {"model": "claude-opus-5-6"}}}

`role` is one of the configured models (`bookforge_model_<role>`), `model` any model ID; with both,
`model` wins. The file is read at every use, so a change needs no restart. Whatever it says wrong
is ignored with a log line, once per change of the file. Use it through `profiles.overrides()`
and `profiles.save_overrides()`.
"""

import json
import logging
from collections.abc import Collection
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints

from app import jsonfile
from app.config import get_settings
from app.llm.request import Effort

log = logging.getLogger(__name__)

Role = Literal["writer", "analysis", "review", "check", "fast"]
# Profiles that no longer exist; an old entry is harmless
REMOVED = ("rewrite_passage",)


class ProfileOverride(BaseModel):
    """Every field that is None stays as the profile declares it."""

    role: Role | None = None
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None = None
    effort: Effort | None = None


class ProfileOverrides(BaseModel):
    profiles: dict[str, ProfileOverride] = {}


def _path() -> Path:
    return get_settings().bookforge_data / "ai-profiles.json"


# What the last complaints were about: the file is read at every call, but a mistake in it is
# logged once per change
_complained: tuple[Path, str] | None = None


def _read(path: Path) -> tuple[Any, str]:
    """The parsed file (None if unreadable) and its text, or the error, to tell versions apart."""
    try:
        text = jsonfile.read_text(path).removeprefix("\ufeff")  # As some Windows editors save it
    except (OSError, ValueError) as exc:
        return None, repr(exc)
    try:
        return json.loads(text), text
    except ValueError:
        return None, text


def _override(name: str, raw: Any, wrong: list[str]) -> ProfileOverride:
    """Field by field, so a wrong effort leaves the model next to it in force."""
    if not isinstance(raw, dict):
        wrong.append(f"settings of call profile {name!r} that are no object")
        return ProfileOverride()
    values = {}
    for field, value in raw.items():
        if field not in ProfileOverride.model_fields:
            wrong.append(f"unknown field {field!r} of call profile {name!r}")
        elif value is not None:
            try:
                values[field] = getattr(ProfileOverride.model_validate({field: value}), field)
            except ValueError:
                wrong.append(f"{field} {value!r} of call profile {name!r}")
    return ProfileOverride(**values)


def load(known: Collection[str]) -> ProfileOverrides:
    """The usable overrides of the profiles `known`."""
    return _load(known)[0]


def ignores(known: Collection[str]) -> bool:
    """Whether the file says something that does not apply, so replacing it would lose that. An
    entry of a removed profile does not count: nothing is lost with it."""
    return _load(known)[1]


def _load(known: Collection[str]) -> tuple[ProfileOverrides, bool]:
    global _complained
    path = _path()
    if not path.is_file():
        return ProfileOverrides(), False
    data, version = _read(path)
    wrong: list[str] = []
    removed: list[str] = []
    stored = data.get("profiles") if isinstance(data, dict) else None
    if not isinstance(stored, dict):
        wrong.append("the whole file: it is no JSON object with an object `profiles`")
        stored = {}
    elif extra := sorted(set(data) - {"profiles"}):
        wrong.append(f"unknown keys {extra}")
    found = {}
    for name, raw in stored.items():
        if name not in known:
            (removed if name in REMOVED else wrong).append(f"unknown call profile {name!r}")
        elif (override := _override(name, raw, wrong)) != ProfileOverride():
            found[name] = override
    if _complained != (path, version):
        for what in wrong + removed:
            log.warning("%s: ignoring %s", path.name, what)
        _complained = (path, version)
    return ProfileOverrides(profiles=found), bool(wrong)


def save(changed: ProfileOverrides, known: Collection[str]) -> None:
    """Replaces all overrides; without any the file goes, so every profile is as declared."""
    if unknown := sorted(set(changed.profiles) - set(known)):
        raise ValueError(f"Unknown call profiles: {', '.join(unknown)}")
    kept = {n: o.model_dump(exclude_none=True) for n, o in changed.profiles.items()}
    kept = {name: override for name, override in kept.items() if override}
    if kept:
        jsonfile.write_json(_path(), {"profiles": kept})
    else:
        _path().unlink(missing_ok=True)
