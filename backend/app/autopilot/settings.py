"""Autopilot settings per project, stored as autopilot/settings.json in the project folder."""

from app.autopilot.models import AutopilotSettings
from app.jsonfile import JsonDoc
from app.projects import store as projects

DIR = "autopilot"

_doc = JsonDoc(
    lambda slug: projects.project_dir(slug) / DIR / "settings.json",
    AutopilotSettings,
    AutopilotSettings,
)


def get(slug: str) -> AutopilotSettings:
    return _doc.load(slug)


def save(slug: str, data: AutopilotSettings) -> AutopilotSettings:
    _doc.save(slug, data)
    return data
