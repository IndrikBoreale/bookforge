"""Rough cost estimates before expensive actions, based on the actual context size.

Token counts are estimated from characters (no API call needed), with the characters per token
measured from the recorded calls (costs/calibration.py). Output includes an
allowance for thinking tokens, which are billed as output. Prompt-cache reads count only
where the cache entry is still alive for sure (a draft or rewrite right after the last
call, `_cached_input`); otherwise a draft or rewrite pays for writing its entries.
"""

from collections.abc import Callable, Collection
from datetime import UTC, datetime, timedelta
from typing import Literal, get_args

from pydantic import BaseModel

from app.chapters import store as chapters
from app.config import get_settings
from app.costs import calibration, pricing, tracker
from app.errors import bad_request
from app.llm import profiles
from app.projects import store as projects

Action = Literal[
    "review",
    "review_batch",
    "translation",
    "rewrite",
    "draft",
    "autofix",
    "beta_readers",
    "clarify",
    "craft_batch",
    "content_notes",
    "import_consolidate",
]

# Six to seven characters with the space after it
CHARS_PER_WORD = 6.3
THINKING_ALLOWANCE = 4000
REVIEW_OUTPUT = 8000
CLARIFY_OUTPUT = 1500
PROMPT_OVERHEAD = 1500  # task texts and genre notes not built here
# Cache lifetimes (llm/blocks.py): the stable book block for an hour, a prefix for 5 minutes
BOOK_BLOCK_TTL = timedelta(hours=1)
PREFIX_TTL = timedelta(minutes=5)
# Calls that send the book block without an answer schema, so a draft can read what they wrote; the
# planning calls do so only with BOOKFORGE_PLAN_SHARES_CACHE (generation/plan_call.py)
BOOK_PROFILES = calibration.TEXT_PROFILES
PLAN_PROFILES = ("clarify", "scene_plan")


class Estimate(BaseModel):
    action: Action
    model: str
    batch: bool
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float
    budget: tracker.Budget
    exceeds_budget: bool


type Figures = tuple[str, bool, int, int, int] | tuple[str, bool, int, int, int, float]
"""model, batch, calls, input tokens, output tokens and optionally an own cost in USD."""
type Requests = list[tuple[int, int]]
"""Input and output tokens per call."""


def _ratio(model: str | None) -> float:
    """`model` matters for the older tokenizer only; the project is the request's."""
    return calibration.chars_per_token(model, tracker.current().project).chars_per_token


def tokens(text: str, model: str | None = None) -> int:
    return int(len(text) / _ratio(model)) + 1


def word_tokens(words: int, model: str | None = None) -> int:
    """The tokens of `words` words of prose."""
    return int(words * CHARS_PER_WORD / _ratio(model))


def price_each(model: str, requests: Requests, batch: bool = False) -> float:
    """Each call is priced by itself, as a higher price for long prompts applies per call: neither
    to their sum, nor hidden in their average if only one is long."""
    return sum(
        pricing.cost_usd(model, batch=batch, input_tokens=inp, output_tokens=out)
        for inp, out in requests
    )


def figures(model: str, batch: bool, requests: Requests) -> Figures:
    """What an estimator returns for calls of different lengths."""
    inp, out = (sum(tokens) for tokens in zip(*requests, strict=True)) if requests else (0, 0)
    return model, batch, len(requests), inp, out, price_each(model, requests, batch)


def price(model: str, calls: int, inp: int, out: int, batch: bool = False) -> float:
    """Cost of `calls` calls of the same length with these totals (else `price_each`)."""
    if not calls:
        return 0.0
    each = {"input_tokens": round(inp / calls), "output_tokens": round(out / calls)}
    return pricing.cost_usd(model, batch=batch, **each) * calls


def _review(slug: str, batch: bool = False) -> Figures:
    from app.book import review, review_chunks
    from app.generation import context

    project = projects.get_project(slug)
    bible = context.bible_text(slug, project.language)
    book = review._book_chapters(slug)
    text = "".join(content for _n, _title, content in book)
    model = profiles.model("book_review")
    if not review_chunks.needs_parts(book, bible, slug):
        return model, batch, 1, tokens(bible + text, model) + PROMPT_OVERHEAD, REVIEW_OUTPUT
    # Long book: one call per part and a synthesis, each with the shared context (Bible and
    # chapter summaries) and the parts' findings feeding the synthesis
    summaries = "".join(c.summary for c in chapters.list_chapters(slug))
    shared = tokens(bible + summaries, model) + PROMPT_OVERHEAD
    parts = review_chunks.parts(book)
    requests = [
        (shared + tokens("".join(content for _n, _title, content in part), model), REVIEW_OUTPUT)
        for part in parts
    ]
    requests.append((shared + len(parts) * REVIEW_OUTPUT // 2, REVIEW_OUTPUT))
    return figures(model, batch, requests)


def _translation(slug: str) -> Figures:
    from app.translation import service

    _target, source = service.require_translation(slug)
    numbers = service.require_chapters(slug, source.slug)
    model = profiles.model("translation_chapter")
    system = tokens(service.system_prompt(slug), model)
    requests = []
    for n in numbers:
        prompt = tokens(service._chapter_prompt(source.slug, n), model)
        content = chapters.current_content(source.slug, n)
        output = int(tokens(content, model) * 1.1) + THINKING_ALLOWANCE
        requests.append((system + prompt, output))
    requests.append((system + PROMPT_OVERHEAD, 2000))  # Title and book details
    return figures(model, True, requests)


def _chapter(
    slug: str, number: int, rewrite: bool, exclude: Collection[str] = ()
) -> tuple[str, bool, int, int, int]:
    project = projects.get_project(slug)
    chapters.get_chapter(slug, number)
    model = profiles.model("translation_chapter" if project.translation_of else "draft")
    if project.translation_of:
        from app.translation import service

        previous = chapters.current_content(slug, number) if rewrite else ""
        prompt = service.system_prompt(slug) + service._chapter_prompt(
            project.translation_of, number, previous, "x" if rewrite else ""
        )
        source_words = len(chapters.current_content(project.translation_of, number).split())
        output = word_tokens(source_words, model) + THINKING_ALLOWANCE
        return model, False, 1, tokens(prompt, model), output
    from app.generation import context, pipeline

    system, base, task, _kind = pipeline.draft_parts(slug, number, "x" if rewrite else "", exclude)
    texts = [*system, base, task]
    inp = sum(tokens(t, model) for t in texts) + PROMPT_OVERHEAD
    output = word_tokens(context.target_words(project, number), model) + THINKING_ALLOWANCE
    cached = _cached_input(slug, number, system, base, model)
    # What is not read is written: the book block for an hour, the chapter context and the
    # blocks behind it (blocks.split_changing) for five minutes
    book = tokens(system[0], model) if system else 0
    write_1h = 0 if cached else book
    write_5m = sum(tokens(b, model) for b in system[1:])
    write_5m += 0 if cached > book else tokens(base, model)
    cost = pricing.cost_usd(
        model,
        input_tokens=inp - cached - write_1h - write_5m,
        cache_read_tokens=cached,
        cache_write_tokens=write_1h + write_5m,
        cache_write_1h_tokens=write_1h,
        output_tokens=output,
    )
    return model, False, 1, inp, output, cost


def _cached_input(slug: str, number: int, system: list[str], base: str, model: str) -> int:
    """Prompt tokens a draft or rewrite reads from the cache for sure: the stable book block
    within an hour of the project's last call that left one it can read, the chapter context
    (cached prefix) within five minutes of the chapter's last draft or rewrite."""
    now = datetime.now(UTC)
    # An entry belongs to one model, and one of a call with an answer schema only to that schema
    leave_a_book = BOOK_PROFILES
    if get_settings().bookforge_plan_shares_cache:
        leave_a_book += PLAN_PROFILES
    last = tracker.last_call_at(slug, profiles=leave_a_book, model=model)
    if not system or last is None or now - last > BOOK_BLOCK_TTL:
        return 0
    cached = tokens(system[0], model)
    last_draft = tracker.last_call_at(slug, number, ("draft", "rewrite"))
    if last_draft is not None and now - last_draft <= PREFIX_TTL:
        cached += tokens(base, model)
    return cached


def _clarify(slug: str, number: int) -> tuple[str, bool, int, int, int]:
    from app.generation import context

    project = projects.get_project(slug)
    chapters.get_chapter(slug, number)
    prompt = context.system_prompt(project, number) + context.chapter_context(
        project, number, include_examples=False
    )
    model = profiles.model("clarify")
    return (
        model,
        False,
        1,
        tokens(prompt, model) + PROMPT_OVERHEAD,
        CLARIFY_OUTPUT + THINKING_ALLOWANCE,
    )


type Estimator = Callable[[str, int | None, Collection[str]], Figures]

_estimators: dict[str, tuple[Estimator, bool]] = {}


def register_estimator(action: Action, fn: Estimator, chapter: bool = False) -> None:
    """`fn(slug, chapter, exclude)` estimates `action`; `chapter=True`: it needs a chapter.
    A new action also needs its name in `Action` (the OpenAPI type)."""
    if action not in get_args(Action):
        raise ValueError(f"Estimate action {action!r} is missing in Action")
    _estimators[action] = (fn, chapter)


def estimators() -> list[str]:
    return list(_estimators)


register_estimator("review", lambda slug, chapter, exclude: _review(slug))
register_estimator("review_batch", lambda slug, chapter, exclude: _review(slug, batch=True))
register_estimator("translation", lambda slug, chapter, exclude: _translation(slug))
register_estimator(
    "draft", lambda slug, n, exclude: _chapter(slug, n, False, exclude), chapter=True
)
register_estimator(
    "rewrite", lambda slug, n, exclude: _chapter(slug, n, True, exclude), chapter=True
)
register_estimator("clarify", lambda slug, n, exclude: _clarify(slug, n), chapter=True)


@calibration.once()
def estimate(
    slug: str, action: Action, chapter: int | None = None, exclude: Collection[str] = ()
) -> Estimate:
    fn, needs_chapter = _estimators[action]
    if needs_chapter and chapter is None:
        raise bad_request("costs.chapter_required")
    model, batch, calls, inp, out, *own = fn(slug, chapter, exclude)
    cost = own[0] if own else price(model, calls, inp, out, batch)
    return make(slug, action, model, batch, calls, inp, out, cost)


def make(
    slug: str,
    action: Action,
    model: str,
    batch: bool,
    calls: int,
    inp: int,
    out: int,
    cost: float,
) -> Estimate:
    """An estimate with the project budget, for actions that compute their own figures."""
    budget = tracker.get_budget(slug)
    return Estimate(
        action=action,
        model=model,
        batch=batch,
        calls=calls,
        input_tokens=inp,
        output_tokens=out,
        cost_usd=cost,
        budget=budget,
        exceeds_budget=budget.limit_usd is not None and budget.spent_usd + cost > budget.limit_usd,
    )
