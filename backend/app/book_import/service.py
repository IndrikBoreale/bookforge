"""Import a finished book as a series volume.

The import itself makes no Claude calls: it creates a project after the series' last
volume with one chapter per heading. process() then gives every imported chapter its
summary and Bible suggestions and approves it, so the recap of earlier volumes and the
series Bible work exactly as for volumes written in BookForge. The suggestions stay
"proposed" in the volume's Bible until the author confirms them.
"""

import logging
from datetime import UTC, datetime
from pathlib import Path

from app import jsonfile
from app.book_import.models import ImportState, ImportStatus
from app.book_import.split import split_book
from app.busy import Busy
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.clock import now_iso
from app.costs.tracker import usage_context
from app.errors import bad_request
from app.jobs.registry import Entry, register_kind
from app.llm.tasks import error_code, run_safely
from app.prefill import service as prefill
from app.prefill.models import PrefillSource
from app.projects import store as projects
from app.projects.models import Project
from app.series import store as series_store

log = logging.getLogger(__name__)

_running = Busy()  # the in-process guard; import_state.json survives a restart

SOURCE_FILE = "import_source.json"
STATE_FILE = "import_state.json"
# Listing texts drafted after the import; the author bio is left out, it needs facts.
MARKETING_FIELDS = ["blurb", "tagline", "keywords", "categories", "excerpt"]


def import_volume(series_slug: str, filename: str, content: bytes, title: str) -> Project:
    series = series_store.get_series(series_slug)
    name = projects.safe_script_name(filename, projects.UPLOAD_SCRIPT_SUFFIXES)
    extracted = projects.document_extract(name, content)
    split = split_book(extracted.text)
    parts = split.parts
    if not parts:
        raise bad_request("book_import.empty")
    created = series_store.append_new_volume(series, title.strip() or Path(name).stem)
    projects.replace_project(
        projects.get_project(created.slug).model_copy(update={"imported": True})
    )
    for part in parts:
        chapter = chapters.create_chapter(created.slug, ChapterCreate(title=part.title[:200]))
        chapters.add_version(created.slug, chapter.number, part.text, "imported")
    source = prefill.source_from_split(split, extracted.author or "")
    _source_path(created.slug).write_text(source.model_dump_json(), "utf-8")
    return projects.get_project(created.slug)


def _source_path(slug: str) -> Path:
    """Front and back matter of the imported file, kept until process() used them."""
    return projects.project_dir(slug) / SOURCE_FILE


def _state_path(slug: str) -> Path:
    return projects.project_dir(slug) / STATE_FILE


def _load_state(slug: str) -> ImportState:
    return jsonfile.read_model(_state_path(slug), ImportState, ImportState())


def _save_state(slug: str, state: ImportState) -> None:
    jsonfile.write_model(_state_path(slug), state)


def _prefill(slug: str) -> None:
    """Book info suggestions and marketing drafts for the empty listing texts. Runs once:
    the source file is removed afterwards, so a resumed import skips it."""
    from app.marketing import service as marketing

    path = _source_path(slug)
    if not path.is_file():
        return
    source = PrefillSource.model_validate_json(path.read_text("utf-8"))
    summaries = "\n\n".join(c.summary for c in chapters.list_chapters(slug) if c.summary)
    source.summaries = prefill.tail_words(summaries, prefill.SUMMARY_WORDS)
    prefill.collect_safely(slug, source, "import")
    texts = marketing.get_texts(slug)
    empty = [f for f in MARKETING_FIELDS if not getattr(texts, f)]
    if empty:
        run_safely(
            lambda: marketing.generate(slug, empty),
            f"Marketing drafts of imported {slug} not generated",
        )
    path.unlink(missing_ok=True)


def _imported(slug: str) -> list:
    return [
        c
        for c in chapters.list_chapters(slug)
        if c.version_count
        and any(v.kind == "imported" for v in chapters.list_versions(slug, c.number))
    ]


def is_running(slug: str) -> bool:
    """Whether this process is working on the book's import right now (M27 job list)."""
    return slug in _running


def status(slug: str) -> ImportStatus:
    """A run that was still marked as running in the file without running in this process
    was interrupted by a restart; it is not resumed on its own, that would spend money."""
    imported = _imported(slug)
    running = slug in _running
    state = ImportState() if running else _load_state(slug)
    return ImportStatus(
        total=len(imported),
        done=sum(1 for c in imported if c.status == "approved"),
        running=running,
        error=state.error,
        interrupted=state.running_since is not None,
    )


def claim(slug: str) -> bool:
    """Mark the import as running; False if it already runs. Call before process()."""
    return _running.claim(slug)


def process(slug: str) -> None:
    """Summarise, extract Bible suggestions and approve every open imported chapter, then
    write the volume recap. Resumable: approved chapters are skipped. Needs claim()."""
    from app.generation import pipeline
    from app.series import recap

    state = ImportState(running_since=now_iso())
    try:
        _save_state(slug, state)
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
        with usage_context(project=slug, chapter=None, action="import"):
            _prefill(slug)
    except Exception as exc:
        log.exception("Processing the imported book %s failed", slug)
        state.error = error_code(exc)
    finally:
        state.running_since = None
        try:
            _save_state(slug, state)
        finally:
            _running.release(slug)


_first_seen: dict[str, datetime] = {}


def _listed(project: Project) -> list[Entry]:
    """The running import only: finished runs store no timestamps."""
    if not is_running(project.slug):
        _first_seen.pop(project.slug, None)
        return []
    state = status(project.slug)
    started = _first_seen.setdefault(project.slug, datetime.now(UTC))
    return [Entry(started.isoformat(), "running", started, done=state.done, total=state.total)]


register_kind("book_import", _listed, link=lambda slug, e: f"/projects/{slug}/chapters")
