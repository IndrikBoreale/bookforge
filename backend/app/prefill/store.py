"""Suggestions as JSON in the project folder: data/projects/<slug>/prefill.json."""

from pathlib import Path

from app import jsonfile
from app.prefill.models import PrefillSuggestions
from app.projects import store as projects

FILE = "prefill.json"


def _path(slug: str) -> Path:
    return projects.project_dir(slug) / FILE


def get(slug: str) -> PrefillSuggestions | None:
    return jsonfile.read_model(_path(slug), PrefillSuggestions, lenient=False)


def save(slug: str, suggestions: PrefillSuggestions) -> None:
    jsonfile.write_model(_path(slug), suggestions)


def clear(slug: str) -> None:
    _path(slug).unlink(missing_ok=True)
