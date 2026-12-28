"""Whole-book check: continuity (Claude), chapter checks, style drift,
repetitions. The result is stored in project.db."""

import logging
from collections import Counter, defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from app.chapters import store as chapters
from app.chapters.models import ChapterQuote
from app.checks import runner
from app.db import row_to_dict
from app.errors import AppError, bad_request
from app.generation import context
from app.generation.prompts import T
from app.genres import service as genres
from app.jobs.runner import Cancelled
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.outline import service as outline
from app.outline.models import PlanStatus
from app.projects import store as projects
from app.projects.db import connect
from app.prompts import load_prompts
from app.style.metrics import compute_metrics
from app.text.analysis import words
from app.text.stopwords import BY_LANGUAGE

if TYPE_CHECKING:
    from app.book import review_batch

log = logging.getLogger(__name__)

DRIFT_THRESHOLD = 0.25
LENGTH_THRESHOLD = 0.4

Category = Literal[
    "contradiction", "timeline", "knowledge", "open_thread", "name", "earlier_volume"
]


class Finding(BaseModel):
    category: Category
    severity: Literal["high", "medium", "low"]
    chapters: list[int]
    quote: str
    # M20: one verbatim quote per chapter involved, used to locate the fix; old reports
    # have none
    quotes: list[ChapterQuote] = Field(default_factory=list)
    explanation: str
    suggestion: str
    # M26: two to three ways to resolve it, offered as a decision card; old reports have none
    options: list[str] = Field(default_factory=list)


class ChapterCheck(BaseModel):
    number: int
    title: str
    counts: dict[str, int]
    total: int


class DriftRow(BaseModel):
    number: int
    title: str
    words: int
    target_words: int = 0
    sentence_length_mean: float
    dialogue_ratio: float
    flags: list[str] = Field(default_factory=list)


class Repetition(BaseModel):
    phrase: str
    total: int
    chapters: list[int]
    continues: bool = False  # Part of a longer repeated passage


class BookReport(BaseModel):
    created_at: datetime
    # When the texts were read: a later change is not in the report. Old reports have none
    read_at: datetime | None = None
    chapters: list[int]
    continuity: list[Finding] | None
    continuity_error: dict | None = None
    languagetool: str
    checks: list[ChapterCheck]
    drift: list[DriftRow]
    book_means: dict[str, float]
    repetitions: list[Repetition]
    plan: PlanStatus | None = None  # M11: open threads and setups

    @property
    def issue_count(self) -> int:
        return len(self.continuity or []) + sum(c.total for c in self.checks)


class _Finding(BaseModel):
    category: Literal[
        "contradiction", "timeline", "knowledge", "open_thread", "name", "earlier_volume"
    ]
    severity: Literal["high", "medium", "low"]
    chapters: list[int]
    quote: str
    quotes: list[ChapterQuote]
    explanation: str
    suggestion: str
    options: list[str]


class _Review(BaseModel):
    findings: list[_Finding]


REVIEW_SCHEMA = strict_schema(_Review)


class _Findings(BaseModel):
    findings: list[Finding]


R = load_prompts("book_review")
# Thinking at high effort counts too: 16,000 cut the review of a 21-chapter book
REVIEW_MAX_TOKENS = 64_000


def _waiting(slug: str, book: list[tuple[int, str, str]], step: Callable[[str, int], None]):
    """How the logic check waits for its batch. Every request of it reads chapters and Bible."""
    from app.book import review_batch

    def sent() -> tuple:
        return _book_chapters(slug), context.bible_text(slug, projects.get_project(slug).language)

    before = book, sent()[1]
    return review_batch.waiting(step, lambda _custom_id: sent() == before, "continuity")


def _book_chapters(slug: str) -> list[tuple[int, str, str]]:
    result = []
    for chapter in chapters.list_chapters(slug):
        content = chapters.current_content(slug, chapter.number)
        if content.strip():
            result.append((chapter.number, chapter.title, content))
    return result


def continuity(
    slug: str, book: list[tuple[int, str, str]], batch: "review_batch.Waiting | None" = None
) -> list[Finding]:
    """Claude's continuity findings for the whole book. A finding that does not fit
    `Finding` is dropped; the other findings still count (it used to fail the check).
    With `batch`, the check goes over the Batch API at half the price (review_batch.py)."""
    project = projects.get_project(slug)
    from app.book import review_chunks

    if review_chunks.needs_parts(book, context.bible_text(slug, project.language)):
        # A long book: map-reduce below the long-context tier, same findings shape
        return review_chunks.review(project, book, batch)
    lang = project.language
    t = T[lang]
    manuscript = "\n\n".join(
        f"# {t['chapter'].format(number=n)}" + (f": {title}" if title else "") + f"\n\n{text}"
        for n, title, text in book
    )
    from app.autofix import ignore
    from app.series import recap

    prompt = "\n\n".join(
        part
        for part in [
            recap.recap_section(project),
            f"## {t['bible']}\n\n{context.bible_text(slug, lang)}",
            f"## {'Manuskript' if lang == 'de' else 'Manuscript'}\n\n{manuscript}",
            genres.review_section(project),
            outline.review_section(slug, lang),
            R[lang]["task"],
            ignore.review_section(slug, lang),
            recap.review_task(project),
        ]
        if part
    )
    if batch is not None:
        from app.book import review_batch

        return review_batch.findings(
            slug,
            _Findings,
            batch,
            system=R[lang]["system"],
            prompt=prompt,
            schema=REVIEW_SCHEMA,
            max_tokens=REVIEW_MAX_TOKENS,
        ).findings
    result = complete_model(
        _Findings,
        profile="book_review",
        system=R[lang]["system"],
        prompt=prompt,
        schema=REVIEW_SCHEMA,
        max_tokens=REVIEW_MAX_TOKENS,
    )
    return result.findings


def drift(slug: str, book: list[tuple[int, str, str]]) -> tuple[list[DriftRow], dict[str, float]]:
    project = projects.get_project(slug)
    rows = []
    for n, title, text in book:
        m = compute_metrics(text, project.language)
        rows.append(
            DriftRow(
                number=n,
                title=title,
                words=m.word_count,
                sentence_length_mean=m.sentence_length_mean,
                dialogue_ratio=m.dialogue_ratio,
            )
        )
    if not rows:
        return rows, {}
    means = {
        "sentence_length_mean": round(sum(r.sentence_length_mean for r in rows) / len(rows), 2),
        "dialogue_ratio": round(sum(r.dialogue_ratio for r in rows) / len(rows), 3),
        "words": round(sum(r.words for r in rows) / len(rows)),
    }
    target_len = project.style.sentence_length_target
    limits = project.length
    for r in rows:
        r.target_words = context.target_words(project, r.number)
        if abs(r.sentence_length_mean - target_len) > DRIFT_THRESHOLD * target_len:
            r.flags.append(
                "sentence_long" if r.sentence_length_mean > target_len else "sentence_short"
            )
        if len(rows) > 1 and means["dialogue_ratio"] > 0.05:
            ratio = r.dialogue_ratio / means["dialogue_ratio"]
            if ratio > 1 + DRIFT_THRESHOLD * 2:
                r.flags.append("dialogue_high")
            elif ratio < 1 - DRIFT_THRESHOLD * 2:
                r.flags.append("dialogue_low")
        if abs(r.words - r.target_words) > LENGTH_THRESHOLD * r.target_words:
            r.flags.append("too_long" if r.words > r.target_words else "too_short")
        if limits.chapter_words_min and r.words < limits.chapter_words_min:
            r.flags.append("below_min")
        if limits.chapter_words_max and r.words > limits.chapter_words_max:
            r.flags.append("above_max")
    return rows, means


def repetitions(slug: str, book: list[tuple[int, str, str]], limit: int = 20) -> list[Repetition]:
    """Phrases that recur in several chapters. Short ones (3 to 4 words) from three
    occurrences, long ones (5 words or more) from two, because they stand out clearly."""
    project = projects.get_project(slug)
    stop = BY_LANGUAGE[project.language]
    totals: Counter[str] = Counter()
    where: dict[str, set[int]] = defaultdict(set)
    first_seen: dict[str, tuple[int, int]] = {}
    for n, _title, text in book:
        tokens = [w.lower() for w in words(text)]
        for size in range(3, 9):
            for i in range(len(tokens) - size + 1):
                gram = tokens[i : i + size]
                content = [w for w in gram if w not in stop and len(w) > 2]
                if len(content) < 2:
                    continue
                phrase = " ".join(gram)
                first_seen.setdefault(phrase, (n, i))
                totals[phrase] += 1
                where[phrase].add(n)
    candidates = [
        p
        for p, c in totals.items()
        if len(where[p]) >= 2 and c >= (2 if len(p.split()) >= 5 else 3)
    ]

    # Prefer longer phrases, drop contained shorter ones with the same frequency
    # Group overlapping excerpts of the same repeated passage
    # (shared three-word sequence, same chapters, also across gaps) and report only
    # the longest, most frequent phrase per group.
    parent = {p: p for p in candidates}

    def find(p: str) -> str:
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    by_gram: dict[tuple[str, frozenset[int]], str] = {}
    for phrase in candidates:
        t = phrase.split()
        places = frozenset(where[phrase])
        for i in range(len(t) - 2):
            key = (" ".join(t[i : i + 3]), places)
            if key in by_gram:
                parent[find(phrase)] = find(by_gram[key])
            else:
                by_gram[key] = phrase

    groups: dict[str, list[str]] = defaultdict(list)
    for phrase in candidates:
        groups[find(phrase)].append(phrase)
    # Representative: the start of the passage (earliest occurrence), the longest on a tie
    representative: dict[str, bool] = {}
    for members in groups.values():
        rep = min(members, key=lambda p: (first_seen[p], -len(p.split())))
        # Continuation only if the group contains text that goes beyond the representative
        representative[rep] = any(m not in rep for m in members)
    chosen = list(representative)
    chosen.sort(key=lambda p: (-totals[p], p))
    return [
        Repetition(
            phrase=p, total=totals[p], chapters=sorted(where[p]), continues=representative[p]
        )
        for p in chosen[:limit]
    ]


def run_review(
    slug: str,
    with_continuity: bool = True,
    progress: Callable[[str, int], None] | None = None,
    batch: bool = False,
) -> BookReport:
    """`progress(phase, done)` reports the steps of a background run (M27): continuity,
    then one check per chapter, then the summary; it may raise to stop the run. `batch`:
    the logic check goes over the Batch API (background runs only, they can wait)."""
    step = progress or (lambda _phase, _done: None)
    read_at = datetime.now(UTC)
    book = _book_chapters(slug)
    if not book:
        raise bad_request("book.no_text")

    findings = None
    continuity_error = None
    if with_continuity:
        step("continuity", 0)
        try:
            findings = continuity(slug, book, _waiting(slug, book, step) if batch else None)
        except Cancelled:
            raise
        except AppError as exc:  # Claude errors must not prevent the rest of the check
            continuity_error = exc.detail
        except Exception:  # Nor anything unexpected, but its cause must be found
            log.exception("Continuity check of %s failed", slug)
            continuity_error = {"code": "unknown"}

    checks = []
    lt_status = "ok"
    for i, (n, title, text) in enumerate(book):
        step("checks", i)
        issues, status = runner.check_text(slug, text)
        if status != "ok":
            lt_status = status
        counts = dict(Counter(i.kind for i in issues))
        checks.append(ChapterCheck(number=n, title=title, counts=counts, total=len(issues)))

    step("summary", len(book))
    rows, means = drift(slug, book)
    report = BookReport(
        created_at=datetime.now(UTC),
        read_at=read_at,
        chapters=[n for n, _, _ in book],
        continuity=findings,
        continuity_error=continuity_error,
        languagetool=lt_status,
        checks=checks,
        drift=rows,
        book_means=means,
        repetitions=repetitions(slug, book),
        plan=outline.plan_status(slug),
    )
    if findings is not None:
        # Logic problems are shown and fixed at the chapters they involve
        from app.chapters import issues

        known = {c.number for c in chapters.list_chapters(slug)}
        issues.replace_from_review(slug, findings, known)
    # Due plot threads and setups become fixable issues too (M20)
    from app.autofix.sources import sync_plan

    sync_plan(slug)
    # Repeated phrases too; their positions are known (#167)
    from app.autofix.repetitions import sync_repetitions

    sync_repetitions(slug, report.repetitions)
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO book_reports (data, created_at) VALUES (?, ?)",
            (report.model_dump_json(), report.created_at.isoformat()),
        )
    if batch and findings is not None:
        from app.book import review_batch

        for phase in ("", "_parts"):
            review_batch.done(slug, phase)
    return report


def latest(slug: str) -> BookReport | None:
    projects.get_project(slug)
    with connect(slug) as conn:
        row = conn.execute("SELECT data FROM book_reports ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return None
    return BookReport.model_validate(row_to_dict(row, json_fields=("data",))["data"])
