"""Import a finished book as a series volume.

The import itself makes no Claude calls: it creates a project after the series' last
volume with one chapter per heading. process() then gives every imported chapter its
summary and Bible suggestions and approves it, so the recap of earlier volumes and the
series Bible work exactly as for volumes written in BookForge. The suggestions stay
"proposed" in the volume's Bible until the author confirms them.
"""

import logging
import threading
from pathlib import Path

from app.book_import.models import ImportStatus
from app.book_import.split import split_chapters
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.costs.tracker import usage_context
from app.errors import bad_request
from app.llm.tasks import error_code, run_safely
from app.projects import store as projects
from app.projects.models import Project
from app.series import store as series_store

log = logging.getLogger(__name__)

_lock = threading.Lock()
_running: set[str] = set()
_errors: dict[str, str] = {}


def import_volume(series_slug: str, filename: str, content: bytes, title: str) -> Project:
    series = series_store.get_series(series_slug)
    name = projects.safe_script_name(filename, projects.UPLOAD_SCRIPT_SUFFIXES)
    parts = split_chapters(projects.document_text(name, content))
    if not parts:
        raise bad_request("book_import.empty")
    created = series_store.append_new_volume(series, title.strip() or Path(name).stem)
    projects.replace_project(
        projects.get_project(created.slug).model_copy(update={"imported": True})
    )
    for part in parts:
        chapter = chapters.create_chapter(created.slug, ChapterCreate(title=part.title[:200]))
        chapters.add_version(created.slug, chapter.number, part.text, "imported")
    return projects.get_project(created.slug)


def _imported(slug: str) -> list:
    return [
        c
        for c in chapters.list_chapters(slug)
        if c.version_count
        and any(v.kind == "imported" for v in chapters.list_versions(slug, c.number))
    ]


def status(slug: str) -> ImportStatus:
    imported = _imported(slug)
    return ImportStatus(
        total=len(imported),
        done=sum(1 for c in imported if c.status == "approved"),
        running=slug in _running,
        error=_errors.get(slug),
    )


def claim(slug: str) -> bool:
    """Mark the import as running; False if it already runs. Call before process()."""
    with _lock:
        if slug in _running:
            return False
        _running.add(slug)
        _errors.pop(slug, None)
        return True


def process(slug: str) -> None:
    """Summarise, extract Bible suggestions and approve every open imported chapter, then
    write the volume recap. Resumable: approved chapters are skipped. Needs claim()."""
    from app.generation import pipeline
    from app.series import recap

    try:
        project = projects.get_project(slug)
        for chapter in _imported(slug):
            if chapter.status == "approved":
                continue
            with usage_context(project=slug, chapter=chapter.number, action="import"):
                pipeline.extract_entities(slug, chapter.number)
                summary = pipeline.chapter_summary(slug, chapter.number, project.language)
            chapters.mark_approved(slug, chapter.number, summary)
        if project.series:
            series = project.series
            with usage_context(project=slug, chapter=None, action="import"):
                # Optional: without it the recap falls back to the chapter summaries.
                run_safely(
                    lambda: recap.generate_summary(series, slug),
                    f"Volume summary of imported {slug} not generated",
                )
    except Exception as exc:
        log.exception("Processing the imported book %s failed", slug)
        _errors[slug] = error_code(exc)
    finally:
        with _lock:
            _running.discard(slug)
