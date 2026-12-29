"""Import a finished book as a series volume.

The import itself makes no Claude calls: it creates a project after the series' last
volume with one chapter per heading. start() then runs a background job that gives every
imported chapter its summary and Bible suggestions and approves it, so the recap of earlier
volumes and the series Bible work exactly as for volumes written in BookForge. The suggestions stay
"proposed" in the volume's Bible until the author accepts them on the review page (`review.py`).
"""

from collections.abc import Callable
from pathlib import Path
from typing import Final

from app import jsonfile
from app.book_import import analysis, consolidate
from app.book_import.models import ImportStatus
from app.book_import.split import split_book
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.costs import tracker
from app.costs.tracker import usage_context
from app.errors import AppError, bad_request
from app.jobs import runner
from app.jobs.registry import register_kind
from app.jobs.runner import JobHandle
from app.jobs.server import listed
from app.llm.tasks import run_safely
from app.prefill import service as prefill
from app.prefill.models import PrefillSource
from app.projects import store as projects
from app.projects.models import Project
from app.series import store as series_store

KIND: Final = "book_import"
SOURCE_FILE = "import_source.json"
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
        projects.get_project(created.slug).model_copy(update={"imported": True, "finished": True})
    )
    for part in parts:
        chapter = chapters.create_chapter(created.slug, ChapterCreate(title=part.title[:200]))
        chapters.add_version(created.slug, chapter.number, part.text, "imported")
    store_source(created.slug, prefill.source_from_split(split, extracted.author or ""))
    return projects.get_project(created.slug)


def _source_path(slug: str) -> Path:
    """Front and back matter of the imported file, kept until process() used them."""
    return projects.project_dir(slug) / SOURCE_FILE


def store_source(slug: str, source: PrefillSource) -> None:
    jsonfile.write_model(_source_path(slug), source)


def load_source(slug: str) -> PrefillSource | None:
    return jsonfile.read_model(_source_path(slug), PrefillSource, lenient=False)


def _prefill(slug: str) -> None:
    """Book info suggestions and marketing drafts for the empty listing texts. Runs once:
    the source file is removed afterwards, so a resumed import skips it."""
    from app.marketing import service as marketing

    source = load_source(slug)
    if source is None:
        return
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
    _source_path(slug).unlink(missing_ok=True)


def _imported(slug: str) -> list:
    return [
        c
        for c in chapters.list_chapters(slug)
        if c.version_count
        and any(v.kind == "imported" for v in chapters.list_versions(slug, c.number))
    ]


def status(slug: str) -> ImportStatus:
    """Progress from the approved chapters, the run itself from the job runner: a run that
    was still going when the backend stopped reads as interrupted and is not resumed on its
    own, that would spend money."""
    imported = _imported(slug)
    job = runner.get(KIND, slug)
    return ImportStatus(
        total=len(imported),
        done=sum(1 for c in imported if c.status == "approved"),
        running=job is not None and job.status == "running",
        to_review=analysis.waiting(slug),
        error=job.error["code"] if job and job.status == "failed" and job.error else None,
        interrupted=job is not None and job.status == "interrupted",
    )


def start(slug: str) -> None:
    """Process the open imported chapters in a background job; a no-op while one runs."""
    todo = [c.number for c in _imported(slug) if c.status != "approved"]
    _run(slug, len(todo), "import", lambda handle: _process(slug, todo, handle))


def _run(slug: str, total: int, action: str, work: Callable[[JobHandle], None]) -> None:
    try:
        with analysis.deciding:
            runner.start(KIND, slug, total, action, work)
    except AppError as exc:
        if exc.detail.get("code") != "jobs.already_running":
            raise


def finished(slug: str) -> bool:
    """Every imported chapter is approved."""
    return all(c.status == "approved" for c in _imported(slug))


def start_analysis(slug: str) -> None:
    """Claude looks at the whole book, on the author's click: for a book imported before there was
    such a look, and after one that failed. A no-op while the import or an analysis runs."""
    if runner.is_running(KIND, slug):
        return
    if not finished(slug):
        raise bad_request("book_import.unfinished")
    parts = len(consolidate.parts(slug))
    if not parts:
        raise bad_request("book_import.nothing_to_analyse")
    tracker.check_budget()  # Here the author can still confirm it
    confirmed = tracker.current().budget_confirmed

    def work(handle: JobHandle) -> None:
        with usage_context(budget_confirmed=confirmed):
            consolidate.run(slug, lambda done: handle.step(done=done))
        handle.step(done=parts)

    _run(slug, parts, "import_consolidate", work)


def _process(slug: str, todo: list[int], handle: JobHandle) -> None:
    """Summarise, extract Bible suggestions and approve every open imported chapter, then
    merge what they suggest and write the volume recap and the listing drafts.
    Resumable: approved chapters are skipped."""
    from app.generation import pipeline
    from app.series import recap

    project = projects.get_project(slug)
    for i, number in enumerate(todo):
        handle.step(done=i)
        with usage_context(project=slug, chapter=number, action="import"):
            pipeline.extract_entities(slug, number)
            summary = pipeline.chapter_summary(slug, number, project.language)
        chapters.mark_approved(slug, number, summary)
    handle.step(done=len(todo))
    if todo:
        # Without it the review page lists the suggestions as they are and offers to try again
        run_safely(lambda: consolidate.run(slug), f"Entries of imported {slug} not merged")
    if project.series:
        series = project.series
        # Optional: without it the recap falls back to the chapter summaries.
        run_safely(
            lambda: recap.generate_summary(series, slug),
            f"Volume summary of imported {slug} not generated",
        )
    _prefill(slug)


register_kind(KIND, listed(KIND), link=lambda slug, e: f"/projects/{slug}/chapters")
