"""Retrain settings in `data/style_retrain.json` (pattern of `backup/auto.py`)."""

from pathlib import Path

from app import jsonfile
from app.config import get_settings
from app.retrain.models import RetrainSettings

SETTINGS_FILE = "style_retrain.json"


def settings_file() -> Path:
    return get_settings().bookforge_data / SETTINGS_FILE


def load_settings() -> RetrainSettings:
    return jsonfile.read_model(settings_file(), RetrainSettings, RetrainSettings())


def save_settings(data: RetrainSettings) -> RetrainSettings:
    jsonfile.write_model(settings_file(), data)
    return data
