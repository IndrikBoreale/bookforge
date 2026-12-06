"""Retrain settings in `data/style_retrain.json` (pattern of `backup/auto.py`)."""

from pathlib import Path

from app.config import get_settings
from app.jsonfile import JsonDoc
from app.retrain.models import RetrainSettings

SETTINGS_FILE = "style_retrain.json"


def settings_file() -> Path:
    return get_settings().bookforge_data / SETTINGS_FILE


_doc = JsonDoc(settings_file, RetrainSettings, RetrainSettings)
load_settings = _doc.load


def save_settings(data: RetrainSettings) -> RetrainSettings:
    _doc.save(data)
    return data
