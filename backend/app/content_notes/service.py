"""Content notes and age recommendation (feature 7).

Claude (fast model, Batch API, one request `ch-<n>` per chapter) rates each chapter with text
in nine categories from 0 (none) to 3 (strong) and names a few spoiler-free notes. It runs
only when the author starts it. The age recommendation, the genre check and the export page
are computed locally from the stored ratings.
"""

import threading
from collections.abc import Callable, Collection
from datetime import UTC, datetime

from app.bible import store as bible
from app.chapters import store as chapters
from app.checks.runner import content_hash
from app.content_notes import phrases, rating
from app.content_notes.models import (
    CATEGORIES,
    ChapterNotes,
    ChapterRating,
    ContentNotes,
    ContentNotesUpdate,
    RatingAnswer,
    StoredNotes,
)
from app.costs.estimate import register_estimator, tokens
from app.errors import AppError, bad_request
from app.jobs import runner
from app.jobs.registry import register_kind
from app.jobs.runner import JobHandle, ServerJob
from app.jobs.server import listed
from app.jsonfile import JsonDoc
from app.llm import profiles
from app.llm.schema import strict_schema
from app.projects import store as projects
from app.prompts import load_prompts

T = load_prompts("content_notes")
PHASE = "_content_notes"
MAX_TOKENS = 4000  # Up to 1,561 were used on a real book, thinking included
ANSWER_TOKENS = 800

_save_lock = threading.Lock()
store = JsonDoc(
    lambda slug: projects.project_dir(slug) / "content_notes.json", StoredNotes, StoredNotes
)


def _texts(slug: str) -> dict[int, str]:
    """Current text of every chapter that has one."""
    result = {}
    for chapter in chapters.list_chapters(slug):
        if chapter.version_count:
            text = chapters.current_content(slug, chapter.number)
            if text.strip():
                result[chapter.number] = text
    return result


def todo(slug: str) -> list[int]:
    """Chapters with text whose rating is missing or stale, in order."""
    ratings = store.load(slug).ratings
    return [
        n
        for n, text in _texts(slug).items()
        if n not in ratings or ratings[n].content_hash != content_hash(text)
    ]


def text_default(slug: str, levels: dict) -> str:
    project = projects.get_project(slug)
    t = T[project.language]
    named = [t["category"][c] for c in CATEGORIES if levels.get(c, 0) >= rating.NOTE_LEVEL]
    return t["page"].format(items=", ".join(named)) if named else ""


def overview(slug: str) -> ContentNotes:
    project = projects.get_project(slug)
    stored = store.load(slug)
    texts = _texts(slug)
    entities = bible.visible_entities(slug)
    rows = []
    for chapter in chapters.list_chapters(slug):
        current = stored.ratings.get(chapter.number)
        text = texts.get(chapter.number)
        stale = current is not None and (text is None or current.content_hash != content_hash(text))
        if current is not None:
            current = current.model_copy(update={"notes": phrases.shown(current, entities)})
        rows.append(
            ChapterNotes(chapter=chapter.number, title=chapter.title, rating=current, stale=stale)
        )
    rated = [r.rating for r in rows if r.rating is not None]
    book = {c: max((r.levels.get(c, 0) for r in rated), default=0) for c in CATEGORIES}
    age, reasons = rating.min_age(book)
    return ContentNotes(
        chapters=rows,
        book_levels=book,
        min_age=age if rated else None,
        age_reasons=reasons if rated else [],
        target_age=rating.target_age(project),
        export=stored.export,
        text=stored.text,
        text_default=text_default(slug, book),
        todo=todo(slug),
    )


def update(slug: str, data: ContentNotesUpdate) -> ContentNotes:
    projects.get_project(slug)
    with _save_lock:
        stored = store.load(slug)
        if data.export is not None:
            stored.export = data.export
        if data.text is not None:
            stored.text = data.text.strip()
        store.save(slug, stored)
    return overview(slug)


def export_section(slug: str) -> list[tuple[str, list[str]]]:
    """The "Content notes" page for the front matter, if switched on."""
    notes = overview(slug)
    text = notes.text or notes.text_default
    if not notes.export or not text.strip():
        return []
    return [("content_notes", [p for p in text.split("\n\n") if p.strip()])]


# --- Claude, Batch API ------------------------------------------------------


def _request(slug: str, text: str) -> dict:
    project = projects.get_project(slug)
    t = T[project.language]
    return {
        "system": t["system"],
        "prompt": t["task"].format(categories=", ".join(CATEGORIES), text=text),
        "schema": strict_schema(RatingAnswer),
        "max_tokens": MAX_TOKENS,
    }


def _store(slug: str, number: int, hash_: str, answer: RatingAnswer) -> None:
    levels = {item.category: rating.clamp(item.level) for item in answer.levels}
    with _save_lock:
        stored = store.load(slug)
        stored.ratings[number] = ChapterRating(
            chapter=number,
            content_hash=hash_,
            levels={c: levels.get(c, 0) for c in CATEGORIES},
            notes=phrases.of_answer(answer, levels),
            rated_at=datetime.now(UTC),
        )
        store.save(slug, stored)


def run(slug: str, progress: Callable[[str, int], None]) -> int:
    """Rates every chapter of `todo`; returns how many ratings were stored. A chapter whose
    result failed or whose text changed while the batch ran is left for a later run."""
    from app.book import review_batch

    texts = _texts(slug)
    numbers = todo(slug)
    hashes = {n: content_hash(texts[n]) for n in numbers}
    progress("batch", 0)
    errors: dict[str, AppError] = {}

    def unchanged(custom_id: str) -> bool:
        number = int(custom_id.removeprefix("ch-"))
        return content_hash(chapters.current_content(slug, number)) == hashes[number]

    answers = review_batch.answers(
        slug,
        {f"ch-{n}": _request(slug, texts[n]) for n in numbers},
        RatingAnswer,
        review_batch.waiting(progress, unchanged),
        phase=PHASE,
        profile="content_notes",
        errors=errors,
    )
    stored = 0
    for i, number in enumerate(numbers):
        progress("store", i)
        answer = answers.get(f"ch-{number}")
        if answer is None:
            continue
        if not unchanged(f"ch-{number}"):
            continue
        _store(slug, number, hashes[number], answer)
        stored += 1
    review_batch.done(slug, PHASE, errors)
    progress("store", stored)
    return stored


def start(slug: str) -> ServerJob:
    """Rates every chapter whose rating is missing or stale; only on the author's request."""
    total = len(todo(slug))
    if not total:
        raise bad_request("content_notes.nothing_to_rate")

    def work(handle: JobHandle) -> None:
        run(slug, progress=lambda phase, done: handle.step(phase, done))

    return runner.start("content_notes", slug, total, "content_notes", work)


def estimate(slug: str, _chapter: int | None = None, _exclude: Collection[str] = ()):
    texts = _texts(slug)
    numbers = todo(slug)
    inp = sum(tokens(_request(slug, texts[n])["prompt"]) + 400 for n in numbers)
    return profiles.model("content_notes"), True, len(numbers), inp, len(numbers) * ANSWER_TOKENS


register_estimator("content_notes", estimate)
register_kind(
    "content_notes",
    listed("content_notes"),
    link=lambda slug, e: f"/projects/{slug}/book-info",
    cancel=lambda slug, e: f"/api/projects/{slug}/content-notes/job/cancel",
)
