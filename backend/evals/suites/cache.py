"""Stage 1: do the calls around a draft read from the cache what the ones before them wrote?

Clarifying questions, scene plan, draft and a passage in two variants of one chapter are sent in
a row, each once the one before it has answered. Every layout and round has a book of its own (a
mark in the script), so each starts with a cold cache.
"""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from functools import partial

from app.chapters import store as chapters
from app.clarify import service as clarify
from app.generation import scenes
from app.projects import store as projects
from evals import cases as case_tools
from evals import wire
from evals.arms import OPUS_55, Arm, plan_shares_cache
from evals.cases import Case
from evals.rundir import RunDir
from evals.runner import Item
from evals.scoring import FAIL, INCOMPLETE, LOOK, PASS, Criterion, percent
from evals.suites.base import Result, Suite, key_of
from evals.suites.drafts import draft_text
from evals.suites.passages import passage_text

MIN_SHARE = 0.90
STEPS = ("questions", "scenes", "draft", "passage", "variant")
# These can read what the draft wrote: book block, chapter context and Bible block. Book block and
# context alone are 97 % of that in the built-in case, so the pass mark says nothing about the Bible
# block; the report names the parts that were read (`part_read`).
AFTER_DRAFT = ("passage", "variant")


@dataclass(frozen=True)
class Layout:
    """How the app builds its prompts inside the block `activate()` opens."""

    arm: Arm
    activate: Callable[[], AbstractContextManager[object]]


# Nobody reads the answers of this suite, only their usage counts. So they are cut short, unlike
# in every other suite, which leaves `max_tokens` as the app sets it.
CUT_AT = 1500
LAYOUTS = [
    Layout(Arm(OPUS_55, "as shipped", CUT_AT, "today-layout"), partial(plan_shares_cache, False)),
    Layout(Arm(OPUS_55, "as shipped", CUT_AT, "new-layout"), partial(plan_shares_cache, True)),
]


def part_read(usage: dict[str, int], draft: dict[str, int]) -> str:
    """Which of the draft's cached parts a later call read. It reads up to one of its markers:
    behind the book block (one hour), the chapter context or the Bible block (five minutes)."""
    book = draft["cache_read"] + draft["cache_write_1h"]
    read = usage["cache_read"]
    if read < book or not read:
        return "nothing"
    if read == book:
        return "book block"
    whole = book + draft["cache_write_5m"]
    return "book block, context, Bible" if read >= whole else "book block, context"


class CacheSuite(Suite):
    name = "cache"
    stage = 1
    title = "Cache reads around a draft"
    section = "cache"
    arms = [layout.arm for layout in LAYOUTS]
    runs = 2
    limit_usd = 1.5
    pass_marks = [
        "from the second call on, cache reads cover at least 90 % of the book block",
        "a passage and its second variant read at least 90 % of what the draft had in the cache",
    ]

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
        variants = wire.capture_all(lambda: passage_text(slug, case, variants=2), 2)
        return [questions, plan, draft, *variants]

    def items(self, cases: list[Case], run_id: str) -> list[Item]:
        found = []
        for case in cases:
            for layout in self.layouts:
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

    def _shares(self, run: RunDir, prefix: str) -> dict[str, list[float]] | None:
        """Per pass mark the share each call read of what it could: of the book block, which is
        what the first call wrote with the 1-hour lifetime, and of all the draft wrote or read.
        None: an answer is missing."""
        answers = [run.answers.get(f"{prefix}/{step}") for step in STEPS]
        usage = {
            step: a.usage
            for step, a in zip(STEPS, answers, strict=True)
            if a is not None and a.status != wire.ERROR
        }
        if len(usage) < len(STEPS):
            return None
        draft = usage["draft"]
        whole = draft["cache_read"] + draft["cache_write_1h"] + draft["cache_write_5m"]
        book = usage[STEPS[0]]["cache_write_1h"]

        def read(steps: tuple[str, ...], size: int) -> list[float]:
            return [min(1.0, usage[s]["cache_read"] / size) for s in steps] if size else []

        return dict(
            zip(self.pass_marks, (read(STEPS[1:], book), read(AFTER_DRAFT, whole)), strict=True)
        )

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        result = Result(
            details=[
                "| Layout | Round | Call | Read of the book block | of the draft | Parts read |"
            ]
        )
        result.details.append("|---|---|---|---|---|---|")
        for layout in self.layouts:
            name = layout.arm.name
            rounds = [
                (key_of(name, c.id, n), n, self._shares(run, key_of(name, c.id, n)))
                for c in cases
                for n in range(1, self.runs + 1)
            ]
            for key, n, shares in rounds:
                book, whole = (
                    dict(zip(steps, (shares or {}).get(mark, []), strict=False))
                    for steps, mark in zip((STEPS[1:], AFTER_DRAFT), self.pass_marks, strict=True)
                )
                for step in book:
                    draft = parts = "–"
                    if step in whole:
                        draft = percent(whole[step])
                        usage = (run.answers[f"{key}/{s}"].usage for s in (step, "draft"))
                        parts = part_read(*usage)
                    result.details.append(
                        f"| {name} | {n} | {step} | {percent(book[step])} | {draft} | {parts} |"
                    )
            result.criteria += [
                self._criterion(name, mark, [s and s[mark] for _k, _n, s in rounds])
                for mark in self.pass_marks
            ]
        return result

    @staticmethod
    def _criterion(name: str, mark: str, rounds: list[list[float] | None]) -> Criterion:
        if not rounds or any(r is None for r in rounds):
            return Criterion(name, mark, "answers missing", INCOMPLETE)
        if any(not r for r in rounds):
            return Criterion(name, mark, "nothing was written to the cache", LOOK)
        lowest = min(share for r in rounds for share in r or [])
        state = PASS if lowest >= MIN_SHARE else FAIL
        return Criterion(name, mark, f"lowest {percent(lowest)}", state)
