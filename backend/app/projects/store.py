"""Ablage der Projekte im Dateisystem: data/projects/<slug>/project.yaml und script/."""

import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import yaml

from app.config import get_settings
from app.errors import bad_request, conflict, not_found
from app.projects.models import Project, ProjectCreate, ProjectUpdate, ScriptFile

PROJECT_FILE = "project.yaml"
SCRIPT_DIR = "script"
ALLOWED_SCRIPT_SUFFIXES = {".md", ".txt"}
MAX_SCRIPT_BYTES = 5 * 1024 * 1024


def projects_root() -> Path:
    root = get_settings().bookforge_data / "projects"
    root.mkdir(parents=True, exist_ok=True)
    return root


def slugify(text: str) -> str:
    for src, dst in {
        "ä": "ae",
        "ö": "oe",
        "ü": "ue",
        "Ä": "Ae",
        "Ö": "Oe",
        "Ü": "Ue",
        "ß": "ss",
    }.items():
        text = text.replace(src, dst)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:63] or "projekt"


def project_dir(slug: str) -> Path:
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", slug):
        raise not_found("project.not_found", slug=slug)
    path = projects_root() / slug
    if not (path / PROJECT_FILE).is_file():
        raise not_found("project.not_found", slug=slug)
    return path


def _write(project: Project) -> None:
    path = projects_root() / project.slug
    path.mkdir(parents=True, exist_ok=True)
    data = project.model_dump(mode="json")
    tmp = path / (PROJECT_FILE + ".tmp")
    tmp.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), "utf-8")
    tmp.replace(path / PROJECT_FILE)


def _read(path: Path) -> Project:
    return Project.model_validate(yaml.safe_load((path / PROJECT_FILE).read_text("utf-8")))


def list_projects() -> list[Project]:
    projects = [_read(p) for p in projects_root().iterdir() if (p / PROJECT_FILE).is_file()]
    return sorted(projects, key=lambda p: p.updated_at, reverse=True)


def _validate_genre(project: Project) -> None:
    from app.genres.service import validate_settings

    validate_settings(project.genre, project.genre_settings, project.language)


def create_project(data: ProjectCreate) -> Project:
    slug = data.slug or slugify(data.title)
    if (projects_root() / slug).exists():
        raise conflict("project.slug_taken", slug=slug)
    project = Project(slug=slug, **data.model_dump(exclude={"slug"}))
    _validate_genre(project)
    _write(project)
    (projects_root() / slug / SCRIPT_DIR).mkdir(exist_ok=True)
    return project


def get_project(slug: str) -> Project:
    return _read(project_dir(slug))


def update_project(slug: str, data: ProjectUpdate) -> Project:
    project = get_project(slug)
    changes = data.model_dump(mode="json", exclude_unset=True)
    merged = {**project.model_dump(mode="json"), **changes, "updated_at": datetime.now(UTC)}
    updated = Project.model_validate(merged)
    if "genre" in changes and "genre_settings" not in changes and updated.genre != project.genre:
        # Subgenre und abgewählte Richtlinien gehören zum alten Genre
        updated.genre_settings = updated.genre_settings.model_copy(
            update={"subgenre": None, "disabled": []}
        )
    _validate_genre(updated)
    _write(updated)
    return updated


# --- Script-Dateien -------------------------------------------------------


def _script_dir(slug: str) -> Path:
    path = project_dir(slug) / SCRIPT_DIR
    path.mkdir(exist_ok=True)
    return path


def safe_script_name(name: str) -> str:
    base = Path(name).name
    stem, suffix = Path(base).stem, Path(base).suffix.lower()
    if suffix not in ALLOWED_SCRIPT_SUFFIXES:
        raise bad_request("script.invalid_type", allowed=sorted(ALLOWED_SCRIPT_SUFFIXES))
    clean = re.sub(r"[^\w\- ]+", "", stem, flags=re.UNICODE).strip()
    if not clean:
        raise bad_request("script.invalid_name")
    return f"{clean}{suffix}"


def list_script_files(slug: str) -> list[ScriptFile]:
    files = []
    for f in sorted(_script_dir(slug).iterdir()):
        if f.is_file() and f.suffix.lower() in ALLOWED_SCRIPT_SUFFIXES:
            stat = f.stat()
            files.append(
                ScriptFile(
                    name=f.name,
                    size=stat.st_size,
                    updated_at=datetime.fromtimestamp(stat.st_mtime, UTC),
                )
            )
    return files


def save_script_file(slug: str, name: str, content: bytes) -> ScriptFile:
    if len(content) > MAX_SCRIPT_BYTES:
        raise bad_request("script.too_large", max_mb=MAX_SCRIPT_BYTES // (1024 * 1024))
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise bad_request("script.not_utf8") from None
    filename = safe_script_name(name)
    target = _script_dir(slug) / filename
    target.write_text(text.replace("\r\n", "\n"), "utf-8")
    return next(f for f in list_script_files(slug) if f.name == filename)


def read_script_file(slug: str, name: str) -> str:
    path = _script_dir(slug) / safe_script_name(name)
    if not path.is_file():
        raise not_found("script.not_found", name=name)
    return path.read_text("utf-8")


def delete_script_file(slug: str, name: str) -> None:
    path = _script_dir(slug) / safe_script_name(name)
    if not path.is_file():
        raise not_found("script.not_found", name=name)
    path.unlink()


def set_translation_of(slug: str, source_slug: str) -> Project:
    """Projekt als Übersetzung eines anderen markieren."""
    project = get_project(slug).model_copy(
        update={"translation_of": source_slug, "updated_at": datetime.now(UTC)}
    )
    _write(project)
    return project
