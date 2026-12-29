"""The central lists a job kind or a cost action touches stay in step with the registries."""

import json
import re
from pathlib import Path
from typing import get_args

import pytest

from app.costs import estimate, tracker
from app.jobs import registry
from app.jobs.models import JobKind
from app.jobs.queue import tasks

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"
LANGS = ("de", "en")


def _labels(lang: str, *keys: str) -> set[str]:
    """Keys under `keys` across all i18n files of the language (features may add their own)."""
    found: set[str] = set()
    for path in (ROOT / "frontend/src/i18n" / lang).glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        for key in keys:
            data = data.get(key, {}) if isinstance(data, dict) else {}
        found |= set(data)
    return found


def _cost_actions() -> set[str]:
    """Actions costs are booked to: the URL mapping plus every `action="..."` in the code;
    `action=ACTION` and `f"{ACTION}_x"` use the module's or package's `ACTION = "..."`."""
    found = set(tracker.ACTIONS.values())
    for path in APP.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        found |= set(re.findall(r'\baction="(\w+)"', text))
        if re.search(r"\baction=ACTION\b", text):
            found |= set(re.findall(r'^ACTION = "(\w+)"', text, re.M))
        suffixes = re.findall(r'\baction=f"\{ACTION\}_(\w+)"', text)
        if suffixes:
            package = "".join(p.read_text(encoding="utf-8") for p in path.parent.glob("*.py"))
            (prefix,) = set(re.findall(r'^ACTION = "(\w+)"', package, re.M))
            found |= {f"{prefix}_{s}" for s in suffixes}
    return found


def test_every_job_kind_is_registered(client):
    own = {k.name for k in registry.kinds()}
    assert not own & tasks.kinds(), "listed twice"
    assert own | tasks.kinds() == set(get_args(JobKind))


def test_every_estimate_action_is_registered(client):
    assert set(estimate.estimators()) == set(get_args(estimate.Action))


def test_unknown_kinds_are_refused():
    with pytest.raises(ValueError):
        registry.register_kind("nope", lambda project: [], link=lambda slug, e: "/")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        estimate.register_estimator("nope", lambda *args: ("m", False, 1, 1, 1))  # type: ignore[arg-type]


@pytest.mark.parametrize("lang", LANGS)
def test_every_job_kind_has_a_tray_label(lang):
    """The job tray shows `ui.job.kind.<kind>`; a missing key shows the raw key."""
    missing = set(get_args(JobKind)) - _labels(lang, "ui", "job", "kind")
    assert not missing, f"ui.job.kind labels missing in {lang}: {sorted(missing)}"


@pytest.mark.parametrize("lang", LANGS)
def test_every_cost_action_has_a_label(lang):
    """The costs page shows `costs.actions.<action>`; a missing key shows the raw action."""
    missing = _cost_actions() - _labels(lang, "costs", "actions")
    assert not missing, f"costs.actions labels missing in {lang}: {sorted(missing)}"
