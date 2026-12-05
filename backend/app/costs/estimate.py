"""Rough cost estimates before expensive actions, based on the actual context size.

Token counts are estimated from characters (no API call needed). Output includes an
allowance for thinking tokens, which are billed as output. The estimate deliberately ignores
prompt-cache savings, so it tends to be on the safe (higher) side.
"""

from collections.abc import Collection
from typing import Literal

from pydantic import BaseModel

from app.chapters import store as chapters
from app.costs import pricing, tracker
from app.errors import bad_request
from app.llm import profiles
from app.projects import store as projects

Action = Literal["review", "translation", "rewrite", "draft", "autofix", "beta_readers", "clarify"]

CHARS_PER_TOKEN = 3.5
TOKENS_PER_WORD = 1.8
THINKING_ALLOWANCE = 4000
REVIEW_OUTPUT = 8000
CLARIFY_OUTPUT = 1500
PROMPT_OVERHEAD = 1500  # task texts and genre notes not built here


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


def tokens(text: str) -> int:
    return int(len(text) / CHARS_PER_TOKEN) + 1


def _review(slug: str) -> tuple[str, bool, int, int, int]:
    from app.generation import context

    project = projects.get_project(slug)
    text = context.bible_text(slug, project.language)
    for chapter in chapters.list_chapters(slug):
        text += chapters.current_content(slug, chapter.number)
    model = profiles.model("book_review")
    return model, False, 1, tokens(text) + PROMPT_OVERHEAD, REVIEW_OUTPUT


def _translation(slug: str) -> tuple[str, bool, int, int, int]:
    from app.translation import service

    _target, source = service.require_translation(slug)
    numbers = [c.number for c in chapters.list_chapters(source.slug) if c.status == "approved"]
    if not numbers:
        raise bad_request("translation.no_source_chapters")
    system = tokens(service.system_prompt(slug))
    input_tokens = output = 0
    for n in numbers:
        input_tokens += system + tokens(service._chapter_prompt(source.slug, n))
        content = chapters.current_content(source.slug, n)
        output += int(tokens(content) * 1.1) + THINKING_ALLOWANCE
    # Title and book details
    input_tokens += system + PROMPT_OVERHEAD
    output += 2000
    return profiles.model("translation_chapter"), True, len(numbers) + 1, input_tokens, output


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
        output = int(source_words * TOKENS_PER_WORD) + THINKING_ALLOWANCE
        return model, False, 1, tokens(prompt), output
    from app.generation import context, pipeline

    system, prompt, _kind = pipeline._draft_prompt(slug, number, "x" if rewrite else "", exclude)
    output = int(context.target_words(project, number) * TOKENS_PER_WORD) + THINKING_ALLOWANCE
    return model, False, 1, tokens(system) + tokens(prompt) + PROMPT_OVERHEAD, output


def _clarify(slug: str, number: int) -> tuple[str, bool, int, int, int]:
    from app.generation import context

    project = projects.get_project(slug)
    chapters.get_chapter(slug, number)
    prompt = context.system_prompt(project) + context.chapter_context(
        project, number, include_examples=False
    )
    model = profiles.model("clarify")
    return model, False, 1, tokens(prompt) + PROMPT_OVERHEAD, CLARIFY_OUTPUT + THINKING_ALLOWANCE


def estimate(
    slug: str, action: Action, chapter: int | None = None, exclude: Collection[str] = ()
) -> Estimate:
    cost = None
    if action == "autofix":
        from app.autofix import estimate as autofix

        model, batch, calls, inp, out, cost = autofix.estimate(slug)
    elif action == "beta_readers":
        from app.beta_readers import estimate as beta
        from app.beta_readers.models import RunRequest

        model, batch, calls, inp, out, cost = beta.estimate(slug, RunRequest())
    elif action == "review":
        model, batch, calls, inp, out = _review(slug)
    elif action == "translation":
        model, batch, calls, inp, out = _translation(slug)
    else:
        if chapter is None:
            raise bad_request("costs.chapter_required")
        if action == "clarify":
            model, batch, calls, inp, out = _clarify(slug, chapter)
        else:
            model, batch, calls, inp, out = _chapter(
                slug, chapter, rewrite=action == "rewrite", exclude=exclude
            )
    if cost is None:
        cost = pricing.cost_usd(model, input_tokens=inp, output_tokens=out, batch=batch)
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
