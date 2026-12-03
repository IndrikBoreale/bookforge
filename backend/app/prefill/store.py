"""Suggestions as JSON in the project folder: data/projects/<slug>/prefill.json."""

from pathlib import Path

from app.prefill.models import PrefillSuggestions
from app.projects import store as projects

FILE = "prefill.json"


def _path(slug: str) -> Path:
    return projects.project_dir(slug) / FILE


def get(slug: str) -> PrefillSuggestions | None:
    path = _path(slug)
    if not path.is_file():
        return None
    return PrefillSuggestions.model_validate_json(path.read_text("utf-8"))


def save(slug: str, suggestions: PrefillSuggestions) -> None:
    path = _path(slug)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(suggestions.model_dump_json(indent=2), "utf-8")
    tmp.replace(path)


def clear(slug: str) -> None:
    _path(slug).unlink(missing_ok=True)
