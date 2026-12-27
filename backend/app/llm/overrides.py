"""Model and effort per call profile, chosen on this computer (`data/ai-profiles.json`):

    {"profiles": {"clarify": {"role": "review", "effort": "low"},
                  "craft": {"model": "claude-opus-5-6"}}}

`role` is one of the configured models (`bookforge_model_<role>`), `model` any model ID; with both,
`model` wins. The file is read at every use, so a change needs no restart. Whatever it says wrong
is ignored with a log line. Use it through `profiles.overrides()` and `profiles.save_overrides()`.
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

Role = Literal["writer", "analysis", "review", "fast"]


class ProfileOverride(BaseModel):
    """Every field that is None stays as the profile declares it."""

    role: Role | None = None
    model: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None = None
    effort: Effort | None = None


class ProfileOverrides(BaseModel):
    profiles: dict[str, ProfileOverride] = {}


def _path() -> Path:
    return get_settings().bookforge_data / "ai-profiles.json"


def _read() -> Any:
    path = _path()
    try:
        return json.loads(jsonfile.read_text(path)) if path.is_file() else {}
    except (OSError, ValueError):
        log.warning("Ignoring unreadable %s", path)
        return {}


def _override(name: str, raw: Any) -> ProfileOverride:
    """Field by field, so a wrong effort leaves the model next to it in force."""
    values = {}
    for field in ProfileOverride.model_fields:
        if not isinstance(raw, dict) or raw.get(field) is None:
            continue
        try:
            values[field] = getattr(ProfileOverride.model_validate({field: raw[field]}), field)
        except ValueError:
            log.warning("Ignoring %s %r of call profile %r", field, raw[field], name)
    return ProfileOverride(**values)


def load(known: Collection[str]) -> ProfileOverrides:
    """The usable overrides of the profiles `known`."""
    data = _read()
    stored = data.get("profiles") if isinstance(data, dict) else None
    found = {}
    for name, raw in stored.items() if isinstance(stored, dict) else ():
        if name not in known:
            log.warning("Ignoring the settings of an unknown call profile %r", name)
        elif (override := _override(name, raw)) != ProfileOverride():
            found[name] = override
    return ProfileOverrides(profiles=found)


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
