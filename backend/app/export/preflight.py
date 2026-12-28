"""Check before export: errors block the export, warnings don't."""

from typing import Literal

from pydantic import BaseModel, Field

from app.bible import store as bible
from app.export.book import BookData, collect
from app.outline import length
from app.outline import service as outline
from app.projects import covers

Severity = Literal["error", "warning"]


class PreflightItem(BaseModel):
    severity: Severity
    code: str
    params: dict = Field(default_factory=dict)


class Preflight(BaseModel):
    ok: bool
    items: list[PreflightItem]
    chapters: int
    words: int
    # Book length limits for the progress display (None = no limit)
    words_min: int | None = None
    words_max: int | None = None


def _missing(book: BookData) -> list[str]:
    """Parts the export works without."""
    missing = {
        "export.no_imprint": not book.project.book.imprint.strip(),
        "export.no_cover": not covers.has_cover(book.project.slug),
    }
    return [code for code, is_missing in missing.items() if is_missing]


def run(slug: str, review_issue_count: int | None = None) -> tuple[Preflight, BookData]:
    book = collect(slug)
    info = book.project.book
    items: list[PreflightItem] = []

    def add(severity: Severity, code: str, **params) -> None:
        items.append(PreflightItem(severity=severity, code=code, params=params))

    if not book.chapters:
        add("error", "export.no_chapters")
    for chapter in book.chapters:
        if not chapter.content.strip():
            add("error", "export.empty_chapter", number=chapter.number)
    if not book.project.title.strip():
        add("error", "export.no_title")
    if not info.author.strip():
        add("error", "export.no_author")
    if book.skipped:
        add("warning", "export.skipped_chapters", numbers=", ".join(map(str, book.skipped)))
    for code in _missing(book):
        add("warning", code)
    proposed = [e for e in bible.list_entities(slug) if e.status == "proposed"]
    if proposed:
        add("warning", "export.open_proposals", count=len(proposed))
    untitled = [c.number for c in book.chapters if not c.title.strip()]
    if untitled:
        add("warning", "export.untitled_chapters", numbers=", ".join(map(str, untitled)))
    plan = outline.plan_status(slug)
    if plan.open_threads:
        add(
            "warning",
            "export.open_threads",
            count=len(plan.open_threads),
            titles=", ".join(t.title for t in plan.open_threads),
        )
    if plan.open_setups:
        add("warning", "export.open_setups", count=len(plan.open_setups))
    if review_issue_count:
        add("warning", "export.review_findings", count=review_issue_count)

    limits = book.project.length
    counts = {c.number: len(c.content.split()) for c in book.chapters}
    lengths = length.report(counts, limits)
    for issue in lengths.issues:
        add(
            "warning",
            f"export.length_{issue}",
            words=lengths.total,
            chapters=lengths.chapters,
            book_min=limits.book_words_min,
            book_max=limits.book_words_max,
            chapters_min=limits.chapters_min,
            chapters_max=limits.chapters_max,
            chapter_min=limits.chapter_words_min,
            chapter_max=limits.chapter_words_max,
            numbers=", ".join(
                map(str, lengths.short_chapters if "below" in issue else lengths.long_chapters)
            ),
        )
    words = lengths.total
    ok = not any(i.severity == "error" for i in items)
    preflight = Preflight(
        ok=ok,
        items=items,
        chapters=len(book.chapters),
        words=words,
        words_min=limits.book_words_min,
        words_max=limits.book_words_max,
    )
    return preflight, book
