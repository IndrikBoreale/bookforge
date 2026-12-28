"""Approved chapters of a project as a separate library entry, so later chapters
get matching passages from what has already been written as style examples."""

import threading
from datetime import UTC, datetime

from app import jsonfile
from app.chapters import store as chapters
from app.db import connect
from app.hooks import on_chapter_approved
from app.library import store as library
from app.library.models import DEFAULT_WEIGHT
from app.llm.tasks import run_safely
from app.projects import store as projects
from app.style.metrics import compute_metrics
from app.style.passages import index_item


def item_for_project(slug: str) -> int | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM library_items WHERE source_project = ?", (slug,)
        ).fetchone()
    return row["id"] if row else None


# Two approvals at once would create two entries, or store the older state of the book last
_rebuilding = threading.Lock()


def refresh(slug: str) -> int | None:
    """Rebuild and index the library entry from all approved chapters."""
    with _rebuilding:
        item_id = _rebuild(slug)
    if item_id is not None:
        index_item(item_id)
    return item_id


def _rebuild(slug: str) -> int | None:
    project = projects.get_project(slug)
    if project.translation_of or project.variant_of:
        return None
    texts = [
        chapters.current_content(slug, c.number)
        for c in chapters.list_chapters(slug)
        if c.status == "approved"
    ]
    text = "\n\n".join(t for t in texts if t.strip())
    item_id = item_for_project(slug)
    if not text:
        if item_id:
            library.delete_item(item_id)
        return None

    metrics = compute_metrics(text, project.language)
    with connect() as conn:
        if item_id is None:
            cur = conn.execute(
                "INSERT INTO library_items (title, author, kind, language, weight, filename,"
                " created_at, source_project) VALUES (?, ?, 'own', ?, ?, 'chapters.md', ?, ?)",
                (
                    project.title,
                    project.book.author,
                    project.language,
                    DEFAULT_WEIGHT["own"],
                    datetime.now(UTC).isoformat(),
                    slug,
                ),
            )
            item_id = cur.lastrowid
        conn.execute(
            "UPDATE library_items SET title = ?, genre = ?, word_count = ?, metrics = ?,"
            " index_status = 'pending', fingerprint = NULL, updated_at = ? WHERE id = ?",
            (
                project.title,
                project.genre,
                metrics.word_count,
                metrics.model_dump_json(),
                datetime.now(UTC).isoformat(),
                item_id,
            ),
        )
    jsonfile.write_text(library.item_dir(item_id) / library.TEXT_FILE, text)
    return item_id


@on_chapter_approved
def refresh_safely(slug: str, number: int) -> None:
    run_safely(lambda: refresh(slug), "Style examples could not be updated")
