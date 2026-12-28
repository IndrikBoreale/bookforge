"""An arm: the model and effort one side of a comparison runs with."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from unittest.mock import patch

from app.config import get_settings
from app.llm import profiles

OPUS_55, OPUS_56 = "claude-opus-5-5", "claude-opus-5-6"
SONNET_55, SONNET_56 = "claude-sonnet-5-5", "claude-sonnet-5-6"
HAIKU_55 = "claude-haiku-5-5"
_NAMES = {
    OPUS_55: "opus-5.5",
    OPUS_56: "opus-5.6",
    SONNET_55: "sonnet-5.5",
    SONNET_56: "sonnet-5.6",
    HAIKU_55: "haiku-5.5",
}


@dataclass(frozen=True)
class Arm:
    model: str
    effort: str
    # Tokens one answer is expected to bill, thinking included. An assumption for the dry
    # run until real calls are recorded; the limit never relies on it.
    output: int
    name: str = ""

    def __post_init__(self) -> None:
        if not self.name:
            object.__setattr__(self, "name", f"{_NAMES[self.model]}-{self.effort}")


@contextmanager
def use(profile: str, arm: Arm) -> Iterator[None]:
    """Call profile `profile` runs with the arm's model and effort inside the block. Only this
    process is changed: the collected profile table and the model setting of the role."""
    table = profiles.all_profiles()
    role = table[profile].role
    changed = {**table, profile: profiles.Profile(role, arm.effort)}
    settings = get_settings()
    setting = f"bookforge_model_{role}"
    before = getattr(settings, setting)
    setattr(settings, setting, arm.model)
    try:
        with patch.object(profiles, "_profiles", changed):
            yield
    finally:
        setattr(settings, setting, before)


@contextmanager
def plan_shares_cache(on: bool) -> Iterator[None]:
    """The app's switch BOOKFORGE_PLAN_SHARES_CACHE inside the block."""
    with patch.object(get_settings(), "bookforge_plan_shares_cache", on):
        yield


def check(params: dict, arm: Arm) -> dict:
    """The request really carries the arm. Without this, a change in how the app resolves
    profiles would silently compare a model with itself."""
    found = params["model"], params["output_config"]["effort"]
    if found != (arm.model, arm.effort):
        raise RuntimeError(f"The app built a request for {found}, not for arm {arm.name}.")
    return params
