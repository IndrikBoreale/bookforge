"""The logic check of a long book as map-reduce instead of one call over the whole text.

A book whose single review prompt stays below the review model's long-context price
threshold (SINGLE_CALL_TOKENS when the model has none) goes out in one call as before: that
is cheaper (one answer instead of one per part) and the model sees everything at once. A
longer book is cut into parts of whole chapters (PART_WORDS). Each part is read in full
against the same shared context (series recap, whole Bible, the summaries of all chapters;
a cached system block), and Claude returns its
findings plus flagged passages: facts and doubtful spots the rest of the book must agree
with. A synthesis call then merges the parts' findings and checks the flagged passages
against each other and the summaries, which finds contradictions across parts. Its answer
has the same shape as the single call's, so the report does not change.

No call carries the whole manuscript, so a long book stays below the long-context price
tier. With `batch`, both steps go over the Batch API (review_batch.py)."""

from typing import Any

from pydantic import BaseModel

from app.book import review_batch
from app.book.review import REVIEW_MAX_TOKENS, REVIEW_SCHEMA, Finding, R, _Finding, _Findings
from app.chapters import store as chapters
from app.generation import context
from app.generation.prompts import T
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.projects.models import Project
from app.text.analysis import words

PART_WORDS = 40_000
# Above this prompt size one call loses attention and nears the context window; models with
# a long-context surcharge split at their own, lower threshold
SINGLE_CALL_TOKENS = 200_000
PART_ID = "book-review-part-{}"
PARTS = "_parts"  # The phase of their batch

Book = list[tuple[int, str, str]]


class _Flag(BaseModel):
    chapter: int
    quote: str
    note: str


class _PartReview(BaseModel):
    findings: list[_Finding]
    flags: list[_Flag]


PART_SCHEMA = strict_schema(_PartReview)


def parts(book: Book, limit: int | None = None) -> list[Book]:
    """Consecutive chapters, each part up to `limit` words (a longer chapter stands alone)."""
    result: list[Book] = []
    size = 0
    for chapter in book:
        n = len(words(chapter[2]))
        if not result or size + n > (limit or PART_WORDS):
            result.append([])
            size = 0
        result[-1].append(chapter)
        size += n
    return result


def needs_parts(book: Book, bible: str, slug: str) -> bool:
    """Whether the single review call would cross the long-context threshold."""
    from app.costs import calibration, pricing
    from app.llm import profiles

    model = profiles.model("book_review")
    price, _known = pricing.price_for(model)
    limit = price.long_context.threshold if price.long_context else SINGLE_CALL_TOKENS
    chars = len(bible) + sum(len(text) for _n, _title, text in book)
    ratio = calibration.chars_per_token(model, slug).chars_per_token
    return chars / ratio > limit and len(parts(book)) > 1


def goes_in_parts(project: Project, book: Book, single: dict, batch: bool) -> bool:
    """`needs_parts`, but a batch that is still kept goes on as it was sent, `single` or in
    parts: the measured characters per token may have changed since, and the other way would be
    paid for once more."""
    slug = project.slug
    if batch:
        if review_batch.waits_for(slug, {review_batch.CUSTOM_ID: single}):
            return False
        if review_batch.waits_for(slug, _part_requests(project, book), PARTS):
            return True
    return needs_parts(book, context.bible_text(slug, project.language), slug)


def _manuscript(book: Book, lang: str) -> str:
    t = T[lang]
    return "\n\n".join(
        f"# {t['chapter'].format(number=n)}" + (f": {title}" if title else "") + f"\n\n{text}"
        for n, title, text in book
    )


def _summaries(slug: str, lang: str) -> str:
    t = T[lang]
    return "\n\n".join(
        f"### {t['chapter'].format(number=c.number)}"
        + (f": {c.title}" if c.title else "")
        + f"\n\n{c.summary.strip() or '–'}"
        for c in chapters.list_chapters(slug)
    )


def _shared(project: Project) -> str:
    from app.series import recap

    lang, slug = project.language, project.slug
    r = R[lang]
    sections = [
        recap.recap_section(project),
        f"## {T[lang]['bible']}\n\n{context.bible_text(slug, lang)}",
        f"## {r['summaries']}\n\n{_summaries(slug, lang)}",
    ]
    return "\n\n".join(s for s in sections if s)


def _tail(project: Project) -> list[str]:
    from app.autofix import ignore
    from app.genres import service as genres
    from app.outline import service as outline
    from app.series import recap

    lang = project.language
    return [
        genres.review_section(project),
        outline.review_section(project.slug, lang),
        ignore.review_section(project.slug, lang),
        recap.review_task(project),
    ]


def _part_prompt(project: Project, part: Book) -> str:
    r = R[project.language]
    first, last = part[0][0], part[-1][0]
    sections = [
        f"## {r['part'].format(first=first, last=last)}\n\n" + _manuscript(part, project.language),
        r["part_task"].format(first=first, last=last),
        *_tail(project),
    ]
    return "\n\n".join(s for s in sections if s)


def _synthesis_prompt(project: Project, answers: list[_PartReview]) -> str:
    r = R[project.language]
    found = [f.model_dump_json() for a in answers for f in a.findings]
    flags = [f"- ({f.chapter}) „{f.quote}“: {f.note}" for a in answers for f in a.flags]
    sections = [
        f"## {r['part_findings']}\n\n" + ("\n".join(found) or "–"),
        f"## {r['flags']}\n\n" + ("\n".join(flags) or "–"),
        r["synthesis_task"],
        *_tail(project),
    ]
    return "\n\n".join(s for s in sections if s)


def _system(project: Project) -> Any:
    return [R[project.language]["system"], _shared(project)]


def _part_requests(project: Project, book: Book) -> dict[str, dict]:
    system = _system(project)
    return {
        PART_ID.format(i): {
            "system": system,
            "prompt": _part_prompt(project, part),
            "schema": PART_SCHEMA,
            "max_tokens": REVIEW_MAX_TOKENS,
        }
        for i, part in enumerate(parts(book), start=1)
    }


def review(project: Project, book: Book, batch: review_batch.Waiting | None) -> list[Finding]:
    """Findings of the map-reduce logic check for a book of several parts."""
    requests = _part_requests(project, book)
    if batch is not None:
        answered = review_batch.answers(project.slug, requests, _PartReview, batch, phase=PARTS)
    else:
        answered = {
            custom_id: complete_model(_PartReview, profile="book_review", **request)
            for custom_id, request in requests.items()
        }
    synthesis = {
        "system": _system(project),
        "prompt": _synthesis_prompt(project, list(answered.values())),
        "schema": REVIEW_SCHEMA,
        "max_tokens": REVIEW_MAX_TOKENS,
    }
    if batch is not None:
        result = review_batch.findings(project.slug, _Findings, batch, **synthesis)
    else:
        result = complete_model(_Findings, profile="book_review", **synthesis)
    return result.findings
