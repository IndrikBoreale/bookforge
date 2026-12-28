"""Translation project lookup shared by the translation sub-modules."""

from app.errors import bad_request
from app.projects import store as projects
from app.projects.models import Project

TARGET_LANGUAGE = "en"


# --- Project -----------------------------------------------------------------


def require_target(slug: str) -> Project:
    """The translation itself; its original may be missing."""
    target = projects.get_project(slug)
    if not target.translation_of:
        raise bad_request("translation.not_translation")
    return target


def require_translation(slug: str) -> tuple[Project, Project]:
    target = require_target(slug)
    return target, projects.get_project(target.translation_of)


def find_translation(source_slug: str) -> Project | None:
    return next((p for p in projects.list_projects() if p.translation_of == source_slug), None)
