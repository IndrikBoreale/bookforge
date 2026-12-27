"""Stage 1: does the book block get read from the cache by the calls around a draft?

Clarifying questions, scene plan, draft and passage rewrite of one chapter are sent in a row,
each once the one before it has answered. Every layout and round has a book of its own (a mark
in the script), so each starts with a cold cache.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass

from app.chapters import store as chapters
from app.clarify import service as clarify
from app.generation import scenes
from app.projects import store as projects
from evals import cases as case_tools
from evals import wire
from evals.arms import OPUS_55, Arm
from evals.cases import Case
from evals.rundir import RunDir
from evals.runner import Item
from evals.scoring import FAIL, INCOMPLETE, LOOK, PASS, Criterion, percent
from evals.suites.base import Result, Suite, key_of
from evals.suites.drafts import draft_text
from evals.suites.passages import passage_text

NOT_AVAILABLE = "not available"
MIN_SHARE = 0.90
STEPS = ("questions", "scenes", "draft", "passage")


@dataclass(frozen=True)
class Layout:
    """How the app builds its prompts inside the block `activate()` opens; None: not built yet.

    M32 slice 3 plugs in here: the arm "new-layout" gets a context manager that turns its
    switch on, and "today-layout" one that turns it off."""

    arm: Arm
    activate: Callable[[], AbstractContextManager[object]] | None


# Nobody reads the answers of this suite, only their usage counts. So they are cut short, unlike
# in every other suite, which leaves `max_tokens` as the app sets it.
CUT_AT = 1500
LAYOUTS = [
    Layout(Arm(OPUS_55, "as shipped", CUT_AT, "today-layout"), nullcontext),
    Layout(Arm(OPUS_55, "as shipped", CUT_AT, "new-layout"), None),
]


class CacheSuite(Suite):
    name = "cache"
    stage = 1
    title = "Book block read from the cache"
    section = "cache"
    arms = [layout.arm for layout in LAYOUTS]
    runs = 2
    limit_usd = 1.5
    pass_marks = ["from the second call on, cache reads cover at least 90 % of the book block"]

    def __init__(self, layouts: list[Layout] | None = None) -> None:
        self.layouts = LAYOUTS if layouts is None else layouts

    def item(self, key: str, params: dict, output: int) -> Item:
        return super().item(key, {**params, "max_tokens": CUT_AT}, output)

    def _requests(self, case: Case, slug: str, mark: str) -> list[dict]:
        book, number = case.book, case.number
        empty = Case(case.id, book, "")
        case_tools.create_project(empty, slug, f"<!-- {mark} -->\n\n{book.script}", words=1000)
        questions = wire.capture(lambda: clarify.ask(slug, number))
        plan = wire.capture(lambda: scenes.generate(projects.get_project(slug), number))
        case_tools.set_scene_plan(slug, number, book.cache)
        draft = wire.capture(lambda: draft_text(slug, number))
        chapters.add_version(slug, number, case.text, "generated")
        passage = wire.capture(lambda: passage_text(slug, case))
        return [questions, plan, draft, passage]

    def items(self, cases: list[Case], run_id: str) -> list[Item]:
        found = []
        for case in cases:
            for layout in self.layouts:
                if layout.activate is None:
                    continue
                name = layout.arm.name
                for number in range(1, self.runs + 1):
                    with layout.activate():
                        requests = self._requests(
                            case, f"{case.id}-{name}-{number}", f"{run_id} {name} {number}"
                        )
                    found += [
                        self.item(f"{key_of(name, case.id, number)}/{step}", p, layout.arm.output)
                        for step, p in zip(STEPS, requests, strict=True)
                    ]
        return found

    def _shares(self, run: RunDir, prefix: str) -> list[float] | None:
        """Per call after the first: tokens read from the cache against the book block, which
        is what the first call wrote with the 1-hour lifetime. None: an answer is missing."""
        answers = [run.answers.get(f"{prefix}/{step}") for step in STEPS]
        usage = [a.usage for a in answers if a is not None and a.status != wire.ERROR]
        if len(usage) < len(STEPS):
            return None
        book = usage[0]["cache_write_1h"]
        return [min(1.0, u["cache_read"] / book) for u in usage[1:]] if book else []

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        result = Result(details=["| Layout | Round | Call | Share of the book block read |"])
        result.details.append("|---|---|---|---|")
        for layout in self.layouts:
            name, mark = layout.arm.name, self.pass_marks[0]
            if layout.activate is None:
                result.criteria.append(Criterion(name, mark, NOT_AVAILABLE, NOT_AVAILABLE))
                continue
            rounds = [
                (n, self._shares(run, key_of(name, c.id, n)))
                for c in cases
                for n in range(1, self.runs + 1)
            ]
            for n, shares in rounds:
                for step, share in zip(STEPS[1:], shares or [], strict=False):
                    result.details.append(f"| {name} | {n} | {step} | {percent(share)} |")
            result.criteria.append(self._criterion(name, mark, [s for _n, s in rounds]))
        return result

    @staticmethod
    def _criterion(name: str, mark: str, rounds: list[list[float] | None]) -> Criterion:
        if not rounds or any(r is None for r in rounds):
            return Criterion(name, mark, "answers missing", INCOMPLETE)
        if any(not r for r in rounds):
            return Criterion(name, mark, "the first call wrote no 1-hour block", LOOK)
        lowest = min(share for r in rounds for share in r or [])
        state = PASS if lowest >= MIN_SHARE else FAIL
        return Criterion(name, mark, f"lowest {percent(lowest)}", state)
