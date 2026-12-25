"""Chapters and their versions.

Workflow per chapter: planned -> plan_approved -> review_pending -> auto_checked ->
approved. Chapters may be planned ahead (any number), but a chapter is only written once
its plan is approved and all previous chapters are accepted. Approved chapters are locked.
Translation projects have no plan step: their chapters come from the original."""

from pathlib import Path

from app import hooks, jsonfile
from app.bible import store as bible
from app.chapters import issues as chapter_issues
from app.chapters.models import (
    Chapter,
    ChapterCreate,
    ChapterDetail,
    ChapterUpdate,
    Version,
    VersionInfo,
    VersionKind,
)
from app.clock import now_iso
from app.errors import AppError, bad_request, conflict, not_found
from app.projects.db import connect
from app.projects.store import get_project, project_dir, slugify
from app.prompts import load_prompts
from app.text.analysis import words
from app.variants import guards as variants

CHAPTER_DIR = "chapters"
CHAPTER_LABEL = load_prompts("export", "chapter")


def _word_count(text: str) -> int:
    return len(words(text))


def _chapter_from_row(conn, row, open_counts=None) -> Chapter:
    latest = conn.execute(
        "SELECT content FROM chapter_versions WHERE chapter = ? ORDER BY version DESC LIMIT 1",
        (row["number"],),
    ).fetchone()
    count = conn.execute(
        "SELECT COUNT(*) FROM chapter_versions WHERE chapter = ?", (row["number"],)
    ).fetchone()[0]
    if open_counts is None:
        open_counts = chapter_issues.open_counts(conn)
    return Chapter(
        **dict(row),
        word_count=_word_count(latest["content"]) if latest else 0,
        version_count=count,
        open_issues=open_counts.get(row["number"], 0),
    )


def list_chapters(slug: str) -> list[Chapter]:
    with connect(slug) as conn:
        rows = conn.execute("SELECT * FROM chapters ORDER BY number").fetchall()
        counts = chapter_issues.open_counts(conn)
        return [_chapter_from_row(conn, r, counts) for r in rows]


def get_chapter(slug: str, number: int) -> Chapter:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM chapters WHERE number = ?", (number,)).fetchone()
        if row is None:
            raise not_found("chapter.not_found", number=number)
        return _chapter_from_row(conn, row)


def current_content(slug: str, number: int) -> str:
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT content FROM chapter_versions WHERE chapter = ? ORDER BY version DESC LIMIT 1",
            (number,),
        ).fetchone()
    return row["content"] if row else ""


def list_versions(slug: str, number: int) -> list[VersionInfo]:
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT * FROM chapter_versions WHERE chapter = ? ORDER BY version DESC", (number,)
        ).fetchall()
    return [VersionInfo(**dict(r), word_count=_word_count(r["content"])) for r in rows]


def get_version(slug: str, number: int, version: int) -> Version:
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT * FROM chapter_versions WHERE chapter = ? AND version = ?", (number, version)
        ).fetchone()
    if row is None:
        raise not_found("chapter.version_not_found", number=number, version=version)
    return Version(**dict(row), word_count=_word_count(row["content"]))


def get_detail(slug: str, number: int) -> ChapterDetail:
    from app.generation import pipeline, writing

    # First: a request that ends meanwhile then shows as running with its result, never the
    # chapter before it with nothing running
    running = pipeline.running_request(slug, number)
    chapter = get_chapter(slug, number)
    proposed = [
        e for e in bible.list_entities(slug) if e.status == "proposed" and e.first_chapter == number
    ]
    return ChapterDetail(
        **chapter.model_dump(),
        content=current_content(slug, number),
        running=running,
        unfinished=None if running else writing.unfinished(slug, number),
        versions=list_versions(slug, number),
        proposed_entities=proposed,
        issues=chapter_issues.list_issues(slug, status="open", chapter=number),
        fixed_issues=chapter_issues.awaiting_approval(slug, _approved(slug), number),
    )


def _approved(slug: str) -> set[int]:
    with connect(slug) as conn:
        rows = conn.execute("SELECT number FROM chapters WHERE status = 'approved'").fetchall()
    return {r["number"] for r in rows}


def _is_translation(slug: str) -> bool:
    from app.projects.store import get_project

    return bool(get_project(slug).translation_of)


def create_chapter(slug: str, data: ChapterCreate) -> Chapter:
    """Appends a planned chapter. Planning ahead is allowed, writing is gated later."""
    if _is_translation(slug):
        raise conflict("translation.chapters_from_source")
    with connect(slug) as conn:
        last = conn.execute("SELECT MAX(number) FROM chapters").fetchone()[0] or 0
        now = now_iso()
        conn.execute(
            "INSERT INTO chapters (number, title, brief, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (last + 1, data.title.strip(), data.brief, now, now),
        )
    return get_chapter(slug, last + 1)


def ensure_chapter(slug: str, number: int, title: str = "") -> Chapter:
    """Create a chapter with a fixed number if it is missing (translation projects)."""
    with connect(slug) as conn:
        now = now_iso()
        conn.execute(
            "INSERT OR IGNORE INTO chapters (number, title, created_at, updated_at)"
            " VALUES (?, ?, ?, ?)",
            (number, title.strip(), now, now),
        )
    return get_chapter(slug, number)


def require_editable(slug: str, number: int) -> Chapter:
    variants.require_open(slug, number)
    chapter = get_chapter(slug, number)
    if chapter.status == "approved":
        raise conflict("chapter.locked", number=number)
    return chapter


def require_plan_editable(slug: str, number: int) -> Chapter:
    """Title, notes and scene plan can only change while the plan is not approved."""
    chapter = require_editable(slug, number)
    if chapter.status != "planned" and not _is_translation(slug):
        raise conflict("chapter.plan_locked", number=number)
    return chapter


def require_writable(slug: str, number: int) -> Chapter:
    """Text may only be generated once the plan is approved and every previous
    chapter is accepted (its summary is part of the context)."""
    chapter = require_editable(slug, number)
    if _is_translation(slug):
        return chapter
    if chapter.status == "planned":
        raise conflict("chapter.plan_not_approved", number=number)
    with connect(slug) as conn:
        open_chapter = conn.execute(
            "SELECT number FROM chapters WHERE number < ? AND status != 'approved'"
            " ORDER BY number LIMIT 1",
            (number,),
        ).fetchone()
    if open_chapter is not None:
        raise conflict("chapter.previous_not_approved", number=open_chapter["number"])
    return chapter


def _set_status(slug: str, number: int, status: str) -> Chapter:
    with connect(slug) as conn:
        conn.execute(
            "UPDATE chapters SET status = ?, updated_at = ? WHERE number = ?",
            (status, now_iso(), number),
        )
    return get_chapter(slug, number)


def approve_plan(slug: str, number: int) -> Chapter:
    chapter = require_editable(slug, number)
    if chapter.status != "planned":
        raise conflict("chapter.plan_locked", number=number)
    if not (chapter.brief.strip() or chapter.beats.strip()):
        raise bad_request("chapter.no_plan", number=number)
    return _set_status(slug, number, "plan_approved")


def reopen_plan(slug: str, number: int) -> Chapter:
    """Back to planning, only while no text exists."""
    chapter = require_editable(slug, number)
    if chapter.status != "plan_approved" or chapter.version_count > 0:
        raise conflict("chapter.plan_has_text", number=number)
    return _set_status(slug, number, "planned")


def mark_auto_checked(slug: str, number: int) -> Chapter:
    """The automatic check ran on the current text."""
    chapter = get_chapter(slug, number)
    if chapter.status in ("review_pending", "auto_checked"):
        return _set_status(slug, number, "auto_checked")
    return chapter


def update_chapter(slug: str, number: int, data: ChapterUpdate) -> Chapter:
    require_plan_editable(slug, number)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if changes:
        sets = ", ".join(f"{key} = ?" for key in changes)
        with connect(slug) as conn:
            conn.execute(
                f"UPDATE chapters SET {sets}, updated_at = ? WHERE number = ?",
                (*changes.values(), now_iso(), number),
            )
    return get_chapter(slug, number)


def add_version(
    slug: str, number: int, content: str, kind: VersionKind, feedback: str = ""
) -> Chapter:
    require_editable(slug, number)
    content = content.strip()
    if not content:
        raise AppError(400, "chapter.empty")
    with connect(slug) as conn:
        last = (
            conn.execute(
                "SELECT MAX(version) FROM chapter_versions WHERE chapter = ?", (number,)
            ).fetchone()[0]
            or 0
        )
        conn.execute(
            "INSERT INTO chapter_versions (chapter, version, kind, content, feedback, created_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (number, last + 1, kind, content, feedback, now_iso()),
        )
        # New text: both checks are due again
        conn.execute(
            "UPDATE chapters SET status = 'review_pending', updated_at = ? WHERE number = ?",
            (now_iso(), number),
        )
    return get_chapter(slug, number)


def _chapter_file(slug: str, chapter: Chapter):
    name = f"{chapter.number:02d}"
    if chapter.title:
        name += "-" + slugify(chapter.title)
    return project_dir(slug) / CHAPTER_DIR / f"{name}.md"


def _remove_chapter_files(slug: str, number: int, keep: Path | None = None) -> None:
    folder = project_dir(slug) / CHAPTER_DIR
    if folder.is_dir():
        prefix = f"{number:02d}"
        for path in folder.glob(f"{prefix}*.md"):
            if path.suffix != ".md" or path == keep:
                continue
            if path.stem == prefix or path.stem.startswith(prefix + "-"):
                path.unlink()


def mark_approved(slug: str, number: int, summary: str, *, version: int | None = None) -> Chapter:
    """Accepts the chapter. With `version` (the text the caller analysed) only while it is
    still the latest one; compared in the same statement, so no save can slip in between."""
    with connect(slug) as conn:
        now = now_iso()
        updated = conn.execute(
            "UPDATE chapters SET status = 'approved', summary = :summary, approved_at = :now,"
            " updated_at = :now WHERE number = :number AND (:version IS NULL OR :version ="
            " (SELECT MAX(version) FROM chapter_versions WHERE chapter = :number))",
            {"summary": summary, "now": now, "number": number, "version": version},
        ).rowcount
    if version is not None and not updated:
        raise conflict("chapter.auto_check_missing", number=number)
    chapter = get_chapter(slug, number)
    path = _chapter_file(slug, chapter)
    language = get_project(slug).language
    heading = chapter.title or CHAPTER_LABEL[language].format(number=number)
    jsonfile.write_text(path, f"# {heading}\n\n{current_content(slug, number)}\n")
    _remove_chapter_files(slug, number, keep=path)  # of a former title
    return chapter


def reopen(slug: str, number: int) -> Chapter:
    variants.require_open(slug, number)
    chapter = get_chapter(slug, number)
    if chapter.status != "approved":
        raise conflict("chapter.not_approved", number=number)
    later = [c for c in list_chapters(slug) if c.number > number]
    # In translations chapters don't depend on each other, each one may be reopened
    if later and not _is_translation(slug):
        raise conflict("chapter.has_later", number=number)
    with connect(slug) as conn:
        conn.execute(
            "UPDATE chapters SET status = 'review_pending', approved_at = NULL, updated_at = ?"
            " WHERE number = ?",
            (now_iso(), number),
        )
    _remove_chapter_files(slug, number)
    return get_chapter(slug, number)


def unlock_for_fix(slug: str, number: int) -> Chapter:
    """A logic problem is fixed in an accepted chapter: unlike reopen() this is allowed
    even when later chapters exist, because only this error changes. The chapter has to
    pass both checks again."""
    variants.require_open(slug, number)
    chapter = get_chapter(slug, number)
    if chapter.version_count == 0:
        raise bad_request("chapter.no_draft", number=number)
    if chapter.status != "approved":
        return chapter
    with connect(slug) as conn:
        conn.execute(
            "UPDATE chapters SET status = 'review_pending', approved_at = NULL, updated_at = ?"
            " WHERE number = ?",
            (now_iso(), number),
        )
    _remove_chapter_files(slug, number)
    return get_chapter(slug, number)


def delete_chapter(slug: str, number: int) -> None:
    chapter = require_editable(slug, number)
    if any(c.number > number for c in list_chapters(slug)):
        raise conflict("chapter.has_later", number=number)
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapters WHERE number = ?", (number,))
    for entity in bible.list_entities(slug):
        if entity.status == "proposed" and entity.first_chapter == number:
            bible.delete_entity(slug, entity.id)
    # The approval writes the summary, and reopening keeps it
    hooks.chapter_deleted(slug, number, was_approved=bool(chapter.summary))
