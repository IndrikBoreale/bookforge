"""Autopilot settings per project, stored as autopilot/settings.json in the project folder."""

from app import jsonfile
from app.autopilot.models import AutopilotSettings
from app.projects import store as projects

DIR = "autopilot"


def _path(slug: str):
    return projects.project_dir(slug) / DIR / "settings.json"


def get(slug: str) -> AutopilotSettings:
    return jsonfile.read_model(_path(slug), AutopilotSettings, AutopilotSettings())


def save(slug: str, data: AutopilotSettings) -> AutopilotSettings:
    jsonfile.write_model(_path(slug), data)
    return data
