"""Retrain settings in `data/style_retrain.json` (pattern of `backup/auto.py`)."""

import logging
from pathlib import Path

from app.config import get_settings
from app.retrain.models import RetrainSettings

SETTINGS_FILE = "style_retrain.json"
log = logging.getLogger(__name__)


def settings_file() -> Path:
    return get_settings().bookforge_data / SETTINGS_FILE


def load_settings() -> RetrainSettings:
    path = settings_file()
    if not path.is_file():
        return RetrainSettings()
    try:
        return RetrainSettings.model_validate_json(path.read_text("utf-8"))
    except ValueError:
        log.warning("Invalid %s, using defaults", path)
        return RetrainSettings()


def save_settings(data: RetrainSettings) -> RetrainSettings:
    path = settings_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(data.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)
    return data
