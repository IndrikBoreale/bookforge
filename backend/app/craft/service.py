"""Craft review of a chapter: metrics compared with the style profile and the book average,
plus Claude's editorial comment. The last review per chapter is kept as a JSON file in the
project folder (craft/chapter-<n>.json) so it survives a reload."""

import logging
import re
import statistics
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from app.bible import store as bible
from app.chapters import store as chapters
from app.checks.runner import content_hash
from app.craft import metrics as craft_metrics
from app.craft.prompts import T
from app.errors import bad_request
from app.genres import service as genres
from app.hooks import on_chapter_deleted
from app.jsonfile import JsonDoc
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.projects import store as projects
from app.projects.models import Project

log = logging.getLogger(__name__)

CRAFT_DIR = "craft"
MAX_FINDINGS = 12

# Metrics shown in the comparison table, in display order.
COMPARED = [
    "dialogue_ratio",
    "sentence_length_mean",
    "sentence_length_p90",
    "paragraph_length_mean",
    "lexical_variety",
    "adverbs_per_1000",
    "filter_words_per_1000",
    "repetitions_per_1000",
]
# The style profile (M2) only knows these.
PROFILE_KEYS = {
    "dialogue_ratio",
    "sentence_length_mean",
    "sentence_length_p90",
    "paragraph_length_mean",
    "lexical_variety",
}

FindingCategory = Literal[
    "tension", "show_tell", "pov", "pacing", "scene_goal", "dialogue", "genre", "other"
]
Severity = Literal["low", "medium", "high"]
Pacing = Literal["slow", "balanced", "rushed"]


class Comparison(BaseModel):
    key: str
    value: float
    profile: float | None
    book: float | None


class CraftMetricsView(BaseModel):
    chapter: int
    content_hash: str
    metrics: craft_metrics.CraftMetrics
    comparisons: list[Comparison]
    book_chapters: int


class SceneReview(BaseModel):
    index: int
    tension: int
    pacing: Pacing
    goal: str
    conflict: str
    outcome: str
    note: str


class Finding(BaseModel):
    category: FindingCategory
    severity: Severity
    quote: str
    comment: str
    suggestion: str
    offset: int | None = None
    length: int = 0


class CraftReview(BaseModel):
    chapter: int
    content_hash: str
    summary: str
    scenes: list[SceneReview]
    findings: list[Finding]
    created_at: datetime


class CraftOverview(CraftMetricsView):
    review: CraftReview | None
    review_stale: bool = False


class _Finding(BaseModel):
    category: FindingCategory
    severity: Severity
    quote: str
    comment: str
    suggestion: str


class _Review(BaseModel):
    summary: str
    scenes: list[SceneReview]
    findings: list[_Finding]


class _Answer(BaseModel):
    """The answer as read: invalid scenes and findings are dropped."""

    summary: str
    scenes: list[SceneReview]
    findings: list[Finding]


REVIEW_SCHEMA = strict_schema(_Review)


def _chapter_text(slug: str, number: int) -> str:
    chapters.get_chapter(slug, number)
    text = chapters.current_content(slug, number)
    if not text.strip():
        raise bad_request("chapter.no_draft", number=number)
    return text


def _names(slug: str) -> list[str]:
    names = []
    for entity in bible.visible_entities(slug):
        if entity.type == "character":
            names += [entity.name, *entity.aliases]
    return names


def _profile_values(slug: str) -> dict[str, float]:
    from app.style.profile import overview

    try:
        aggregated = overview(slug).aggregated
    except Exception:
        log.exception("Style profile could not be loaded for the craft review")
        return {}
    if aggregated is None:
        return {}
    return {key: getattr(aggregated, key) for key in PROFILE_KEYS}


def _book_average(slug: str, number: int, project: Project, names: list[str]) -> tuple[dict, int]:
    values: dict[str, list[float]] = {key: [] for key in COMPARED}
    count = 0
    for chapter in chapters.list_chapters(slug):
        if chapter.number == number or chapter.version_count == 0:
            continue
        text = chapters.current_content(slug, chapter.number)
        if not text.strip():
            continue
        m = craft_metrics.compute(text, project.language, names)
        for key in COMPARED:
            values[key].append(getattr(m, key))
        count += 1
    averages = {k: round(statistics.fmean(v), 3) for k, v in values.items() if v}
    return averages, count


def chapter_metrics(slug: str, number: int) -> CraftMetricsView:
    project = projects.get_project(slug)
    text = _chapter_text(slug, number)
    names = _names(slug)
    m = craft_metrics.compute(text, project.language, names)
    profile = _profile_values(slug)
    book, book_chapters = _book_average(slug, number, project, names)
    comparisons = [
        Comparison(key=key, value=getattr(m, key), profile=profile.get(key), book=book.get(key))
        for key in COMPARED
    ]
    return CraftMetricsView(
        chapter=number,
        content_hash=content_hash(text),
        metrics=m,
        comparisons=comparisons,
        book_chapters=book_chapters,
    )


# --- Anchoring quotes in the text -------------------------------------------------------

QUOTE_CHARS = "„“”‚‘’\"'»«›‹"


def anchor(text: str, quote: str) -> tuple[int, int] | None:
    """Find a quoted passage in the chapter, tolerant of whitespace, quotation marks and
    a shortened quote. Returns (offset, length) or None."""
    tokens = [t for t in quote.strip().strip(QUOTE_CHARS + " …").split() if t]
    if not tokens:
        return None

    def pattern(parts: list[str]) -> str:
        escaped = []
        for part in parts:
            core = re.escape(part.strip(QUOTE_CHARS))
            escaped.append(rf"[{re.escape(QUOTE_CHARS)}]*{core}[{re.escape(QUOTE_CHARS)}]*")
        return r"\s+".join(escaped)

    for size in (len(tokens), 8, 5):
        if size > len(tokens) or (size < len(tokens) and size < 4):
            continue
        m = re.search(pattern(tokens[:size]), text, flags=re.IGNORECASE)
        if m:
            return m.start(), m.end() - m.start()
    return None


def _anchored(text: str, findings: list[Finding]) -> list[Finding]:
    result = []
    for finding in findings:
        spot = anchor(text, finding.quote) if finding.quote.strip() else None
        offset, length = spot if spot else (None, 0)
        result.append(finding.model_copy(update={"offset": offset, "length": length}))
    return result


# --- Claude review -----------------------------------------------------------------------


def _review_path(slug: str, number: int):
    return projects.project_dir(slug) / CRAFT_DIR / f"chapter-{number}.json"


@on_chapter_deleted
def delete_review(slug: str, number: int) -> None:
    _review_path(slug, number).unlink(missing_ok=True)


_reviews = JsonDoc(_review_path, CraftReview)
load_review = _reviews.load


def _save_review(slug: str, review: CraftReview) -> None:
    _reviews.save(slug, review.chapter, review)


def _fmt(value: float | None, percent: bool = False) -> str:
    if value is None:
        return "–"
    return f"{value:.0%}" if percent else f"{value:.1f}"


def _prompt(project: Project, number: int, text: str, view: CraftMetricsView) -> str:
    t = T[project.language]
    chapter = chapters.get_chapter(project.slug, number)
    m = view.metrics
    profile = {c.key: c.profile for c in view.comparisons}
    parts = []
    meta = []
    if chapter.title.strip():
        meta.append(f"{t['title']}: {chapter.title.strip()}")
    if chapter.brief.strip():
        meta.append(f"### {t['brief']}\n\n{chapter.brief.strip()}")
    if chapter.beats.strip():
        meta.append(f"### {t['beats']}\n\n{chapter.beats.strip()}")
    scenes = [
        f"### {t['scene'].format(index=s.index)}\n\n{text[s.offset : s.offset + s.length]}"
        for s in m.scenes
    ]
    parts.append(f"## {t['chapter'].format(number=number)}\n\n" + "\n\n".join(meta + scenes))
    person = m.person if m.person != "unknown" else t["unknown"]
    parts.append(
        f"## {t['metrics']}\n\n"
        + t["metrics_lines"].format(
            dialogue=m.dialogue_ratio,
            profile_dialogue=_fmt(profile.get("dialogue_ratio"), percent=True),
            sentence=m.sentence_length_mean,
            profile_sentence=_fmt(profile.get("sentence_length_mean")),
            adverbs=m.adverbs_per_1000,
            filters=m.filter_words_per_1000,
            repeats=m.repetitions_per_1000,
            person=person,
        )
    )
    review = genres.review_section(project)
    if review:
        parts.append(review)
    parts.append(t["task"].format(number=number))
    return "\n\n".join(parts)


def _system(project: Project) -> str:
    t = T[project.language]
    guideline = project.style_profile.guideline.strip()
    if not guideline:
        return t["system"]
    return f"{t['system']}\n\n## {t['style']}\n\n{guideline}"


class ReviewRequest(BaseModel):
    """Everything one review call needs, and what its answer is stored against."""

    system: str
    prompt: str
    text: str
    view: CraftMetricsView


def review_request(slug: str, number: int) -> ReviewRequest:
    project = projects.get_project(slug)
    text = _chapter_text(slug, number)
    view = chapter_metrics(slug, number)
    return ReviewRequest(
        system=_system(project),
        prompt=_prompt(project, number, text, view),
        text=text,
        view=view,
    )


def store_review(
    slug: str, number: int, text: str, view: CraftMetricsView, answer: _Answer
) -> CraftOverview:
    """Clamps Claude's answer to the chapter's scenes, anchors the quotes and saves it."""
    scene_count = len(view.metrics.scenes)
    scenes = [
        scene.model_copy(update={"tension": max(1, min(10, scene.tension))})
        for scene in answer.scenes
        if 1 <= scene.index <= scene_count
    ]
    findings = answer.findings[:MAX_FINDINGS]
    review = CraftReview(
        chapter=number,
        content_hash=view.content_hash,
        summary=answer.summary.strip(),
        scenes=sorted({s.index: s for s in scenes}.values(), key=lambda s: s.index),
        findings=_anchored(text, findings),
        created_at=datetime.now(UTC),
    )
    _save_review(slug, review)
    return CraftOverview(**view.model_dump(), review=review)


def run_review(slug: str, number: int) -> CraftOverview:
    request = review_request(slug, number)
    answer = complete_model(
        _Answer,
        profile="craft",
        system=request.system,
        prompt=request.prompt,
        schema=REVIEW_SCHEMA,
    )
    return store_review(slug, number, request.text, request.view, answer)


def overview(slug: str, number: int) -> CraftOverview:
    """Fresh metrics plus the last saved review. Quotes are re-anchored in the current
    text so markers stay correct after edits."""
    view = chapter_metrics(slug, number)
    review = load_review(slug, number)
    stale = False
    if review is not None:
        text = chapters.current_content(slug, number)
        review = review.model_copy(update={"findings": _anchored(text, review.findings)})
        stale = review.content_hash != view.content_hash
    return CraftOverview(**view.model_dump(), review=review, review_stale=stale)
