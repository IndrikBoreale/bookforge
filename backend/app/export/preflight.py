"""Check before export: errors block the export, warnings don't."""

from typing import Literal

from pydantic import BaseModel, Field

from app.bible import store as bible
from app.export.book import BookData, collect
from app.outline import service as outline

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
    if not info.imprint.strip():
        add("warning", "export.no_imprint")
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

    words = sum(len(c.content.split()) for c in book.chapters)
    ok = not any(i.severity == "error" for i in items)
    return Preflight(ok=ok, items=items, chapters=len(book.chapters), words=words), book
