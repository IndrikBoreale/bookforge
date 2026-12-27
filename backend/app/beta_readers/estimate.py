"""Cost estimate of a beta reading run (M13 estimate action `beta_readers`).

Built from the actual prompts: phase A for the recaps not cached yet, phase B per chapter
that will be read (an uncached recap counts with a typical size), both via the Batch API at
half price; phase C as one normal call over all reactions. Prompt caching is ignored.
"""

from app.beta_readers import jobs, reading
from app.beta_readers import reading_store as saved
from app.beta_readers.models import RunRequest
from app.costs import calibration
from app.costs.estimate import (
    PROMPT_OVERHEAD,
    THINKING_ALLOWANCE,
    price,
    register_estimator,
    tokens,
)
from app.errors import bad_request
from app.projects import store as projects

RECAP_WORDS = 160
RECAP_OUTPUT = 400 + THINKING_ALLOWANCE // 4  # effort low: little thinking
REACTION_OUTPUT = 900  # per persona and chapter
REPORT_INPUT = 350  # per persona and chapter, as the compact reaction text
REPORT_OUTPUT = 6000


@calibration.once()
def estimate(slug: str, request: RunRequest) -> tuple[str, bool, int, int, int, float]:
    """model, batch, calls, input tokens, output tokens, cost in USD."""
    projects.get_project(slug)
    personas = jobs.active_personas(slug)
    if not personas:
        raise bad_request("beta.no_personas")
    book = reading.approved_book(slug)
    selected = jobs.select_chapters(book, request)
    if not selected:
        raise bad_request("beta.no_chapters")
    model = jobs.model_id(request.model)

    needed = jobs.needed_recaps(book, selected)
    recaps = saved.get_recaps(slug, {n: book.hashes[n] for n in needed})
    missing = [n for n in needed if n not in recaps]
    inp = out = 0
    for n in missing:
        inp += tokens(book.texts[n]) + PROMPT_OVERHEAD // 3
        out += RECAP_OUTPUT
        recaps[n] = " ".join(["word"] * RECAP_WORDS)

    job = {"scope": request.scope, "model": model, "chapters": selected}
    job["personas"] = [p.id for p in personas]
    system, planned, _reused = jobs.plan_reactions(slug, job, recaps)
    for _n, prompt, *_ in planned:
        inp += tokens(system) + tokens(prompt)
        out += len(personas) * REACTION_OUTPUT + THINKING_ALLOWANCE
    cost = price(model, len(missing) + len(planned), inp, out, batch=True)

    report_in = len(selected) * len(personas) * REPORT_INPUT + PROMPT_OVERHEAD
    report_out = REPORT_OUTPUT + THINKING_ALLOWANCE
    cost += price(model, 1, report_in, report_out)
    calls = len(missing) + len(planned) + 1
    return model, True, calls, inp + report_in, out + report_out, cost


register_estimator("beta_readers", lambda slug, chapter, exclude: estimate(slug, RunRequest()))
