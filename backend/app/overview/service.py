"""The overview of a book (M33): its next step by the rules of docs/features/guided-ui.md, and what
waits for the author. It only reads: it calls no Claude, stores nothing and approves nothing.

A part of the book that cannot be read never hides the others and never counts as done (`_read`)."""

import json
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from urllib.parse import quote

import yaml
from pydantic import ValidationError

from app.autopilot import state as autopilot
from app.bible import store as bible
from app.book import review
from app.book_import import analysis as import_analysis
from app.chapters import issues, planning
from app.chapters import store as chapters
from app.chapters.models import Chapter
from app.errors import AppError
from app.generation import pipeline
from app.jobs import runner
from app.overview.models import (
    ChapterStep,
    NextStep,
    OtherBook,
    Overview,
    StepCode,
    Waiting,
    WaitingKind,
)
from app.prefill import store as prefill
from app.projects import store as projects
from app.projects.models import Project
from app.relations import store as relations
from app.script_review import service as script_review
from app.timeline import script as script_timeline
from app.timeline import store as timeline
from app.translation import batch as translation
from app.variants import guards as variants

log = logging.getLogger(__name__)

# What a damaged file or row raises. Anything else is an error in the program and stays one
UNREADABLE = (
    ValidationError,
    json.JSONDecodeError,
    UnicodeDecodeError,
    OSError,
    sqlite3.DatabaseError,  # A volume also reads the database of its series
)
# Another book as a whole: its project.yaml, too
UNREADABLE_BOOK = (*UNREADABLE, yaml.YAMLError)

# Steps for what is missing before the outline can become chapters, in this order
MISSING: dict[str, StepCode] = {
    "script": "add_script",
    "bible": "fill_bible",
    "timeline": "fill_timeline",
}


def get(slug: str) -> Overview:
    try:
        return _overview(projects.get_project(slug))
    except sqlite3.OperationalError as exc:
        if "locked" not in str(exc):
            raise
        raise AppError(503, "overview.busy") from exc


def _overview(project: Project) -> Overview:
    chapter_list = chapters.list_chapters(project.slug)
    findings = _read(project.slug, "findings", lambda: _findings(project))
    return Overview(
        step=_next_step(project, chapter_list, findings),
        waiting=_waiting(project, findings),
        chapters=chapter_list,
    )


def _read[T](
    slug: str, part: str, load: Callable[[], T], errors: tuple[type[Exception], ...] = UNREADABLE
) -> T | None:
    """One part of the book, or None if it cannot be read."""
    try:
        return load()
    except errors as exc:
        if not _is_damage(exc):
            raise
        log.exception("Overview of %s: %s cannot be read", slug, part)
        return None


def _is_damage(exc: Exception) -> bool:
    """SQLite reports wrong SQL and a database in use with the classes of a damaged one."""
    if isinstance(exc, sqlite3.OperationalError):
        return not any(text in str(exc) for text in ("no such", "syntax error", "locked"))
    return not isinstance(exc, sqlite3.ProgrammingError)


# --- Next step -------------------------------------------------------------------------


def chapter_step(chapter: Chapter, is_translation: bool) -> ChapterStep:
    """The step the bar above the chapter shows as the current one. `currentStep` in
    `ChapterSteps.tsx` decides that; e2e/39-overview.spec.ts compares the two for every state."""
    has_draft = chapter.version_count > 0
    if is_translation:
        return "chapter_approval" if has_draft else "chapter_draft"
    if chapter.status == "planned":
        return "chapter_plan"
    if not has_draft:
        return "chapter_draft"
    return "chapter_approval" if chapter.status == "auto_checked" else "chapter_check"


def _next_step(project: Project, chapter_list: list[Chapter], findings: int | None) -> NextStep:
    """The first rule that applies; the numbers are those of the table in the spec."""
    slug = project.slug
    if project.finished:  # 1
        return NextStep(code="finished")
    if (number := _being_written(slug, chapter_list)) is not None:  # 2
        return NextStep(code="writing", chapter=number)
    if project.translation_of:
        return _translation_step(project, chapter_list)
    plan = _read(slug, "planning", lambda: planning.status(slug))
    if plan and (step := _script_step(slug, plan.script, plan.outline_entries, chapter_list)):
        return step  # 3, 4
    if step := _open_chapter(chapter_list, False):  # 5
        return step
    if plan is None:
        return NextStep(code="unreadable")

    following = max((c.number for c in chapter_list), default=0) + 1
    if not plan.outline_entries and not chapter_list:  # 6
        return NextStep(code="create_outline")
    if plan.unplanned:  # 7
        for requirement, code in MISSING.items():
            if requirement in plan.missing:
                return NextStep(code=code, by_hand=following)
        return NextStep(code="plan_chapters", count=len(plan.unplanned))
    # Without an outline nothing says that the last chapter is the end of the book
    by_hand = None if plan.outline_entries else following
    return _step_when_approved(project, chapter_list, findings, by_hand)


def _step_when_approved(
    project: Project, chapter_list: list[Chapter], findings: int | None, by_hand: int | None
) -> NextStep:
    slug = project.slug
    if project.variant_of:  # 8
        original = _original_is_here(slug, project.variant_of)
        if original is None:
            return _original_unreadable(project.variant_of)
        if original:
            return NextStep(code="adopt_variant")
    if runner.is_running("book_review", slug):  # 9
        return NextStep(code="review_running", by_hand=by_hand)
    if findings is None:
        return NextStep(code="unreadable", by_hand=by_hand)
    if findings:  # 10
        return NextStep(code="fix_findings", count=findings, by_hand=by_hand)
    reviewed = _read(slug, "book review", lambda: _reviewed(slug, chapter_list))
    if not reviewed:  # 11; a report that cannot be read is no review
        unreadable = reviewed is None
        return NextStep(code="review_book", by_hand=by_hand, report_unreadable=unreadable)
    return NextStep(code="export", by_hand=by_hand)  # 12


def _translation_step(project: Project, chapter_list: list[Chapter]) -> NextStep:
    slug = project.slug
    status = _read(slug, "translation job", lambda: _job_status(slug))
    if status is None:
        return NextStep(code="unreadable")
    if status == "in_progress":  # Its chapters are there already, still empty
        return NextStep(code="translation_running")
    if status == "failed" and any(c.version_count == 0 for c in chapter_list):
        return NextStep(code="translation_failed")
    if step := _open_chapter(chapter_list, True):  # 5
        return step
    untranslated = _read(
        slug, "original", lambda: _untranslated(project, chapter_list), UNREADABLE_BOOK
    )
    if untranslated is None:
        return _original_unreadable(project.translation_of or "")
    return NextStep(code="translate" if untranslated or not chapter_list else "export")  # 12


def _open_chapter(chapter_list: list[Chapter], is_translation: bool) -> NextStep | None:
    chapter = next((c for c in chapter_list if c.status != "approved"), None)
    if chapter is None:
        return None
    return NextStep(code=chapter_step(chapter, is_translation), chapter=chapter.number)


def _job_status(slug: str) -> str:
    job = translation.latest_job(slug)
    return job.status if job else ""


def _original_is_here(slug: str, original: str) -> bool | None:
    def look() -> bool:
        if projects.stored(original) is None:
            return False
        _approved_in(original)  # The comparison reads its chapters
        return True

    return _read(slug, "original", look, UNREADABLE_BOOK)


def _approved_in(original: str) -> set[int]:
    """The approved chapters of another book. `projects.db.connect` would create a missing
    database and bring an old one up to date; this only reads."""
    uri = _uri((projects.project_dir(original) / "project.db").resolve().as_posix())
    try:
        return _approved(f"{uri}?mode=ro")
    except sqlite3.OperationalError as exc:
        if "readonly" not in str(exc):
            raise
        # A write was cut off, e.g. by a power cut: SQLite has to undo it before anyone can read
        return _approved(f"{uri}?mode=rw")


def _uri(path: str) -> str:
    """`Path.as_uri` for SQLite, which takes a network share only without a host."""
    return ("file://" if path.startswith("/") else "file:///") + quote(path, safe="/:")


def _approved(uri: str) -> set[int]:
    with closing(sqlite3.connect(uri, uri=True, timeout=30)) as conn:
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'chapters'").fetchone():
            raise sqlite3.DatabaseError("no chapters table")
        rows = conn.execute("SELECT number FROM chapters WHERE status = 'approved'")
        return {number for (number,) in rows}


def _original_unreadable(original: str) -> NextStep:
    """The book itself is fine: the backups of the original help."""
    stored = _read(original, "project", lambda: projects.stored(original), UNREADABLE_BOOK)
    title = stored.title if stored else original
    book = OtherBook(slug=original, title=title, opens=stored is not None)
    return NextStep(code="original_unreadable", original=book)


def _being_written(slug: str, chapter_list: list[Chapter]) -> int | None:
    for chapter in chapter_list:
        key = (slug, chapter.number)
        if pipeline.running_request(*key) == "draft" or key in autopilot.RUNNING:
            return chapter.number
    return None


def _script_step(
    slug: str, status: str, outline_entries: int, chapter_list: list[Chapter]
) -> NextStep | None:
    if status == "no_script":
        new = not outline_entries and not chapter_list
        return NextStep(code="upload_script", by_hand=1) if new else None
    if status in ("not_analyzed", "stale"):
        return NextStep(code="analyze_script")
    if status == "needs_resolution":
        return NextStep(code="resolve_script", count=script_review.get_review(slug).open_count)
    return None


def _untranslated(project: Project, chapter_list: list[Chapter]) -> bool:
    """The original has new approved chapters."""
    source = project.translation_of or ""
    if projects.stored(source) is None:
        return False
    return bool(_approved_in(source) - {c.number for c in chapter_list})


def _reviewed(slug: str, chapter_list: list[Chapter]) -> bool:
    """Claude read every chapter as it was approved in the last whole-book review. Without
    Claude's part, left out or failed, it was no review of the whole book."""
    report = review.latest(slug)
    if report is None or report.continuity is None:
        return False
    if not {c.number for c in chapter_list} <= set(report.chapters):
        return False
    # Reports from before `read_at` only know when they were done
    read_at = report.read_at or report.created_at
    return all(c.approved_at is None or c.approved_at <= read_at for c in chapter_list)


# --- Waiting for the author -----------------------------------------------------------------


def _waiting(project: Project, findings: int | None) -> list[Waiting]:
    slug = project.slug
    # The proposals of an imported book have a page of their own
    entries: WaitingKind = "import_review" if project.imported else "bible"
    counts: dict[WaitingKind, int | None] = {
        entries: _read(slug, "Story Bible", lambda: _bible_proposals(project))
    }
    if not project.translation_of:  # A translation has no pages for the rest
        counts["timeline"] = _read(slug, "timeline", lambda: _timeline_proposals(slug))
        counts["findings"] = findings
        counts["book_info"] = _read(slug, "prefill", lambda: _book_info_suggestions(slug))
    return [Waiting(kind=kind, count=count) for kind, count in counts.items() if count != 0]


def _bible_proposals(project: Project) -> int:
    slug = project.slug
    if project.imported:
        return import_analysis.waiting(slug)
    return sum(e.status == "proposed" for e in bible.list_entities(slug))


def _book_info_suggestions(slug: str) -> int:
    suggestions = prefill.get(slug)
    return len(suggestions.fields) if suggestions else 0


def _timeline_proposals(slug: str) -> int:
    """Everything on the timeline page with a "proposed" badge. What a plot variant shares with its
    original is left out: the variant cannot confirm it."""
    start = variants.first_open(slug)
    chapter_rows = [c for c in timeline.overview(slug).chapters if c.number >= start]
    return (
        sum(s.status == "proposed" for c in chapter_rows for s in c.states)
        + sum(bool(c.timeline and c.timeline.status == "proposed") for c in chapter_rows)
        + sum(r.proposed and r.chapter >= start for r in relations.list_relations(slug))
        + sum(e.status == "proposed" for e in script_timeline.get_timeline(slug).events)
    )


def _findings(project: Project) -> int:
    """Open findings of the fix queue; a variant cannot fix those of shared chapters only."""
    if project.translation_of:
        return 0
    start = variants.first_open(project.slug)
    found = issues.list_issues(project.slug, "open")
    return sum(max(i.chapters, default=start) >= start for i in found)
