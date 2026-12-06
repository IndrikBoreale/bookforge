"""Cost estimate of "Propose all" (M13 estimate action `autofix`).

Per finding one writer-model proposal call (Batch API from `queue.BATCH_FROM` findings on)
and, on the safe side, one Haiku locate call per chapter involved: a chapter whose quote
does not anchor may need one. Open threads and setups (slice 4) need exactly one locate
call over their candidate chapters and count as one passage. Repetitions (#167) need no
locate call. The real passages are only
known after locating, so each chapter counts with a typical passage and its surrounding text.
"""

from app.autofix.propose import book_prefix
from app.autofix.queue import BATCH_FROM, candidates
from app.autofix.repetitions import SOURCE as REPETITION
from app.autofix.sources import PLAN_SOURCES
from app.chapters import issues as chapter_issues
from app.costs import pricing
from app.costs.estimate import (
    PROMPT_OVERHEAD,
    THINKING_ALLOWANCE,
    TOKENS_PER_WORD,
    register_estimator,
    tokens,
)
from app.generation import context
from app.llm import profiles
from app.projects import store as projects

PASSAGE_WORDS = 500  # Passage plus about 150 words before and after, sometimes two passages
EDIT_TOKENS = 500  # Replacement texts and rationale per chapter
LOCATE_INPUT = 1000  # Up to eight excerpts of about 40 words and the finding
LOCATE_OUTPUT = 1000  # Effort low: little thinking, a list of numbers


def estimate(slug: str) -> tuple[str, bool, int, int, int, float]:
    """model, batch, calls, input tokens, output tokens, cost in USD."""
    project = projects.get_project(slug)
    ids = candidates(slug)
    shared = tokens(context.system_prompt(project)) + tokens(book_prefix(slug, project.language))
    inp = out = locates = 0
    for issue_id in ids:
        issue = chapter_issues.get_issue(slug, issue_id)
        # Threads and setups: one Haiku pick over all candidate chapters, usually one passage
        involved = 1 if issue.source in PLAN_SOURCES else len(issue.chapters) or 1
        finding = issue.quote + issue.explanation + issue.suggestion
        inp += shared + tokens(finding) + PROMPT_OVERHEAD
        inp += int(involved * PASSAGE_WORDS * TOKENS_PER_WORD)
        out += involved * EDIT_TOKENS + THINKING_ALLOWANCE
        locates += 0 if issue.source == REPETITION else involved  # Positions are known
    batch = len(ids) >= BATCH_FROM
    model = profiles.model("autofix_propose")
    cost = pricing.cost_usd(model, input_tokens=inp, output_tokens=out, batch=batch)
    locate_in, locate_out = locates * LOCATE_INPUT, locates * LOCATE_OUTPUT
    cost += pricing.cost_usd(
        profiles.model("autofix_locate"), input_tokens=locate_in, output_tokens=locate_out
    )
    return model, batch, len(ids) + locates, inp + locate_in, out + locate_out, cost


register_estimator("autofix", lambda slug, chapter, exclude: estimate(slug))
