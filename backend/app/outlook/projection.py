"""What the rest of the book will probably cost (M32): the recorded cost of the chapters
written so far, times the chapters the outline still plans. Always a range."""

from statistics import mean, quantiles
from typing import Literal

from pydantic import BaseModel

from app.chapters import store as chapters
from app.db import connect
from app.errors import AppError
from app.outline import store as outlines
from app.projects import store as projects

MIN_CHAPTERS = 3
# A chapter counts only if writing it was recorded: one written before the app recorded costs
# would else look nearly free
WRITING_ACTIONS = ("draft", "rewrite", "autopilot_draft", "translation", "retranslation")
WRITING_PROFILES = ("draft", "autopilot_draft", "translation_chapter")
# Paid once per book, never per chapter (they normally carry no chapter number anyway)
ONE_OFF = (
    "book_review",
    "script_review",
    "outline_generate",
    "outline_derive",
    "prefill",
    "series_recap",
    "relations_book",
    "style_guideline",
    "marketing",
    "appendix",
)
# The range is at least this wide, also when all chapters cost the same
MARGIN = 0.15


class Projection(BaseModel):
    state: Literal["ok", "no_outline", "too_few", "complete"]
    basis_chapters: int = 0
    needed_chapters: int = MIN_CHAPTERS
    remaining_chapters: int = 0
    per_chapter_usd: float | None = None
    low_usd: float | None = None  # For the remaining chapters
    high_usd: float | None = None
    spent_usd: float = 0.0
    total_low_usd: float | None = None  # Spent plus remaining
    total_high_usd: float | None = None
    variant: bool = False  # Then spent and total cover the variant's own calls only


def _chapter_costs(slug: str) -> dict[int, float]:
    """Recorded cost per chapter whose writing was recorded."""
    actions = ", ".join("?" for _ in WRITING_ACTIONS)
    writers = ", ".join("?" for _ in WRITING_PROFILES)
    one_off = ", ".join("?" for _ in ONE_OFF)
    with connect() as conn:
        rows = conn.execute(
            "SELECT chapter, SUM(cost_usd) AS cost,"
            f" MAX(action IN ({actions}) OR COALESCE(profile, '') IN ({writers})) AS written"
            " FROM llm_usage WHERE project = ? AND chapter IS NOT NULL"
            f" AND COALESCE(profile, '') NOT IN ({one_off}) GROUP BY chapter",
            (*WRITING_ACTIONS, *WRITING_PROFILES, slug, *ONE_OFF),
        ).fetchall()
    return {r["chapter"]: r["cost"] for r in rows if r["written"]}


def _planned(slug: str) -> list[int]:
    """The chapters the book shall have: those of the outline; for a translation those the
    original has text for."""
    source = projects.get_project(slug).translation_of
    if source:
        try:
            return [c.number for c in chapters.list_chapters(source) if c.word_count]
        except AppError:  # The original is not on this computer
            return []
    return [e.number for e in outlines.get_outline(slug).entries]


def project(slug: str, spent_usd: float) -> Projection:
    planned = _planned(slug)
    written = {c.number: c.status for c in chapters.list_chapters(slug) if c.word_count}
    costs = {n: c for n, c in _chapter_costs(slug).items() if n in written}
    # A chapter still being worked on has not cost all it will: left out if enough are done
    done = {n: c for n, c in costs.items() if written[n] == "approved"}
    basis = list((done if len(done) >= MIN_CHAPTERS else costs).values())
    remaining = len([n for n in planned if n not in written])
    result = Projection(
        state="ok",
        basis_chapters=len(basis),
        remaining_chapters=remaining,
        spent_usd=spent_usd,
        variant=projects.book_of(slug) != slug,
    )
    if not planned:
        result.state = "no_outline"
    elif not remaining:
        result.state = "complete"
    elif len(basis) < MIN_CHAPTERS:
        result.state = "too_few"
    else:
        usual = mean(basis)
        quarter, _median, three_quarters = quantiles(basis, n=4, method="inclusive")
        result.per_chapter_usd = usual
        result.low_usd = remaining * min(quarter, usual * (1 - MARGIN))
        result.high_usd = remaining * max(three_quarters, usual * (1 + MARGIN))
        result.total_low_usd = spent_usd + result.low_usd
        result.total_high_usd = spent_usd + result.high_usd
    return result
