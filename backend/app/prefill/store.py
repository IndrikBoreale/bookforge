"""Suggestions as JSON in the project folder: data/projects/<slug>/prefill.json."""

from pathlib import Path

from app.jsonfile import JsonDoc
from app.prefill.models import PrefillSuggestions
from app.projects import store as projects

FILE = "prefill.json"


def _path(slug: str) -> Path:
    return projects.project_dir(slug) / FILE


_doc = JsonDoc(_path, PrefillSuggestions, lenient=False)
get, save = _doc.load, _doc.save


def clear(slug: str) -> None:
    _path(slug).unlink(missing_ok=True)
