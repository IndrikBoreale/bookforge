"""Craft reviews of all chapters over the Batch API: half the price, one request per chapter
(custom ID `ch-<n>`, so the cost is booked per chapter). Only chapters with text whose
review is missing or stale (written for another text) are sent.

The batch goes through `book.review_batch.answers` (phase `_craft`): a run that was cancelled
or cut off by a restart goes on with the same batch on the next run instead of paying twice."""

from collections.abc import Callable, Collection

from app.chapters import store as chapters
from app.checks.runner import content_hash
from app.costs.estimate import THINKING_ALLOWANCE, register_estimator, tokens
from app.craft import service
from app.errors import AppError
from app.llm import profiles

PHASE = "_craft"
MAX_TOKENS = 16000
# A summary, scene notes and up to 12 findings
REVIEW_OUTPUT = 4000


def todo(slug: str) -> list[int]:
    """Chapters with text whose craft review is missing or stale, in order."""
    numbers = []
    for chapter in chapters.list_chapters(slug):
        if not chapter.version_count:
            continue
        text = chapters.current_content(slug, chapter.number)
        if not text.strip():
            continue
        review = service.load_review(slug, chapter.number)
        if review is None or review.content_hash != content_hash(text):
            numbers.append(chapter.number)
    return numbers


def run(slug: str, progress: Callable[[str, int], None]) -> int:
    """Reviews every chapter of `todo`; returns how many reviews were stored. A chapter
    whose result failed or whose text changed while the batch ran is left for a later run.
    `progress(phase, done)`: "batch" while waiting ("repeat" while refused
    ones are asked again), then "store" per chapter."""
    from app.book import review_batch

    numbers = todo(slug)
    requests = {n: service.review_request(slug, n) for n in numbers}
    progress("batch", 0)
    errors: dict[str, AppError] = {}

    def unchanged(custom_id: str) -> bool:
        number = int(custom_id.removeprefix("ch-"))
        return _is_current(slug, number, requests[number])

    answers = review_batch.answers(
        slug,
        {f"ch-{n}": _args(r) for n, r in requests.items()},
        service._Answer,
        review_batch.waiting(progress, unchanged),
        phase=PHASE,
        profile="craft",
        errors=errors,
    )
    stored = 0
    for i, number in enumerate(numbers):
        progress("store", i)
        request = requests[number]
        answer = answers.get(f"ch-{number}")
        if answer is None:
            continue
        if not _is_current(slug, number, request):
            continue
        service.store_review(slug, number, request.text, request.view, answer)
        stored += 1
    review_batch.done(slug, PHASE, errors)
    # The finished job's count is the number of stored reviews, not of chapters sent
    progress("store", stored)
    return stored


def _is_current(slug: str, number: int, request) -> bool:
    return content_hash(chapters.current_content(slug, number)) == request.view.content_hash


def _args(request) -> dict:
    return {
        "system": request.system,
        "prompt": request.prompt,
        "schema": service.REVIEW_SCHEMA,
        "max_tokens": MAX_TOKENS,
    }


def estimate(slug: str, _chapter: int | None = None, _exclude: Collection[str] = ()):
    numbers = todo(slug)
    inp = 0
    for n in numbers:
        request = service.review_request(slug, n)
        inp += tokens(request.system) + tokens(request.prompt)
    out = len(numbers) * (REVIEW_OUTPUT + THINKING_ALLOWANCE)
    return profiles.model("craft"), True, len(numbers), inp, out


register_estimator("craft_batch", estimate)
