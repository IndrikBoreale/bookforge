"""Kapitel und ihre Versionen. Regeln: Kapitel entstehen der Reihe nach, ein neues Kapitel
erst nach Freigabe aller vorherigen, freigegebene Kapitel sind gesperrt."""

import re
from datetime import UTC, datetime

from app.bible import store as bible
from app.chapters.models import (
    Chapter,
    ChapterCreate,
    ChapterDetail,
    ChapterUpdate,
    Version,
    VersionInfo,
    VersionKind,
)
from app.errors import AppError, conflict, not_found
from app.projects.db import connect
from app.projects.store import project_dir, slugify
from app.text.analysis import words

CHAPTER_DIR = "chapters"


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _word_count(text: str) -> int:
    return len(words(text))


def _chapter_from_row(conn, row) -> Chapter:
    latest = conn.execute(
        "SELECT content FROM chapter_versions WHERE chapter = ? ORDER BY version DESC LIMIT 1",
        (row["number"],),
    ).fetchone()
    count = conn.execute(
        "SELECT COUNT(*) FROM chapter_versions WHERE chapter = ?", (row["number"],)
    ).fetchone()[0]
    return Chapter(
        **dict(row),
        word_count=_word_count(latest["content"]) if latest else 0,
        version_count=count,
    )


def list_chapters(slug: str) -> list[Chapter]:
    with connect(slug) as conn:
        rows = conn.execute("SELECT * FROM chapters ORDER BY number").fetchall()
        return [_chapter_from_row(conn, r) for r in rows]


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
    chapter = get_chapter(slug, number)
    proposed = [
        e for e in bible.list_entities(slug) if e.status == "proposed" and e.first_chapter == number
    ]
    return ChapterDetail(
        **chapter.model_dump(),
        content=current_content(slug, number),
        versions=list_versions(slug, number),
        proposed_entities=proposed,
    )


def _is_translation(slug: str) -> bool:
    from app.projects.store import get_project

    return bool(get_project(slug).translation_of)


def create_chapter(slug: str, data: ChapterCreate) -> Chapter:
    if _is_translation(slug):
        raise conflict("translation.chapters_from_source")
    with connect(slug) as conn:
        open_chapter = conn.execute(
            "SELECT number FROM chapters WHERE status != 'approved' ORDER BY number LIMIT 1"
        ).fetchone()
        if open_chapter is not None:
            raise conflict("chapter.previous_not_approved", number=open_chapter["number"])
        last = conn.execute("SELECT MAX(number) FROM chapters").fetchone()[0] or 0
        now = _now()
        conn.execute(
            "INSERT INTO chapters (number, title, brief, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (last + 1, data.title.strip(), data.brief, now, now),
        )
    return get_chapter(slug, last + 1)


def ensure_chapter(slug: str, number: int, title: str = "") -> Chapter:
    """Kapitel mit fester Nummer anlegen, falls es fehlt (Übersetzungsprojekte)."""
    with connect(slug) as conn:
        now = _now()
        conn.execute(
            "INSERT OR IGNORE INTO chapters (number, title, created_at, updated_at)"
            " VALUES (?, ?, ?, ?)",
            (number, title.strip(), now, now),
        )
    return get_chapter(slug, number)


def require_editable(slug: str, number: int) -> Chapter:
    chapter = get_chapter(slug, number)
    if chapter.status == "approved":
        raise conflict("chapter.locked", number=number)
    return chapter


def update_chapter(slug: str, number: int, data: ChapterUpdate) -> Chapter:
    require_editable(slug, number)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if changes:
        sets = ", ".join(f"{key} = ?" for key in changes)
        with connect(slug) as conn:
            conn.execute(
                f"UPDATE chapters SET {sets}, updated_at = ? WHERE number = ?",
                (*changes.values(), _now(), number),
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
            (number, last + 1, kind, content, feedback, _now()),
        )
        conn.execute(
            "UPDATE chapters SET status = 'draft', updated_at = ? WHERE number = ?",
            (_now(), number),
        )
    return get_chapter(slug, number)


def _chapter_file(slug: str, chapter: Chapter):
    name = f"{chapter.number:02d}"
    if chapter.title:
        name += "-" + slugify(chapter.title)
    return project_dir(slug) / CHAPTER_DIR / f"{name}.md"


def _remove_chapter_files(slug: str, number: int) -> None:
    folder = project_dir(slug) / CHAPTER_DIR
    if folder.is_dir():
        for path in folder.glob(f"{number:02d}*.md"):
            if re.fullmatch(rf"{number:02d}(-.*)?\.md", path.name):
                path.unlink()


def mark_approved(slug: str, number: int, summary: str) -> Chapter:
    with connect(slug) as conn:
        now = _now()
        conn.execute(
            "UPDATE chapters SET status = 'approved', summary = ?, approved_at = ?,"
            " updated_at = ? WHERE number = ?",
            (summary, now, now, number),
        )
    chapter = get_chapter(slug, number)
    _remove_chapter_files(slug, number)
    path = _chapter_file(slug, chapter)
    path.parent.mkdir(exist_ok=True)
    heading = chapter.title or f"Kapitel {number}"
    path.write_text(f"# {heading}\n\n{current_content(slug, number)}\n", "utf-8")
    return chapter


def reopen(slug: str, number: int) -> Chapter:
    chapter = get_chapter(slug, number)
    if chapter.status != "approved":
        raise conflict("chapter.not_approved", number=number)
    later = [c for c in list_chapters(slug) if c.number > number]
    # In Übersetzungen hängen Kapitel nicht voneinander ab, jedes darf wieder geöffnet werden
    if later and not _is_translation(slug):
        raise conflict("chapter.has_later", number=number)
    with connect(slug) as conn:
        conn.execute(
            "UPDATE chapters SET status = 'draft', approved_at = NULL, updated_at = ?"
            " WHERE number = ?",
            (_now(), number),
        )
    _remove_chapter_files(slug, number)
    return get_chapter(slug, number)


def delete_chapter(slug: str, number: int) -> None:
    require_editable(slug, number)
    if any(c.number > number for c in list_chapters(slug)):
        raise conflict("chapter.has_later", number=number)
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapters WHERE number = ?", (number,))
    for entity in bible.list_entities(slug):
        if entity.status == "proposed" and entity.first_chapter == number:
            bible.delete_entity(slug, entity.id)
