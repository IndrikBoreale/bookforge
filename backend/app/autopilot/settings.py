"""Autopilot settings per project, stored as autopilot/settings.json in the project folder."""

import logging

from app.autopilot.models import AutopilotSettings
from app.projects import store as projects

log = logging.getLogger(__name__)

DIR = "autopilot"


def _path(slug: str):
    return projects.project_dir(slug) / DIR / "settings.json"


def get(slug: str) -> AutopilotSettings:
    path = _path(slug)
    if not path.is_file():
        return AutopilotSettings()
    try:
        return AutopilotSettings.model_validate_json(path.read_text("utf-8"))
    except ValueError:
        log.warning("Ignoring unreadable autopilot settings %s", path)
        return AutopilotSettings()


def save(slug: str, data: AutopilotSettings) -> AutopilotSettings:
    path = _path(slug)
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(data.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)
    return data
