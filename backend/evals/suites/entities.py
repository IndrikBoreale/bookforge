"""Entity extraction after a draft (app/generation/extract.py)."""

from typing import Any

from app.bible import store as bible
from app.bible.models import Entity
from app.generation import extract
from evals.arms import HAIKU_55, SONNET_55, Arm
from evals.cases import Case
from evals.graders import entities as grader
from evals.graders.matching import Grade
from evals.scoring import ArmStats, Mark, percent, points, spread
from evals.suites.base import GradedSuite

MIN_RECALL, MAX_LOSS, MAX_FALSE, MIN_RUN = 0.95, 0.02, 0.05, 0.90


class EntitySuite(GradedSuite):
    name = "entities"
    stage = 2
    title = "Names and terms of a chapter for the Story Bible"
    section = "entities"
    profile = "entity_extraction"
    arms = [Arm(SONNET_55, "low", output=1500), Arm(HAIKU_55, "medium", output=2500)]
    limit_usd = 2.5
    pass_marks = [
        "recall at least 95 %",
        "recall at most 2 points below today",
        "share of false alarms at most 5 points above today",
        "no run with a recall below 90 %",
    ]

    def call(self, slug: str, case: Case) -> list[Entity]:
        extract.extract_entities(slug, case.number)
        return [
            e
            for e in bible.list_entities(slug)
            if e.status == "proposed" and e.first_chapter == case.number
        ]

    def grade(self, case: Case, result: Any) -> Grade:
        assert case.book.entities is not None
        return grader.grade(case.book.entities, result or [])

    def meaning(self, case: Case, expected: str) -> str:
        return expected

    def marks(self, arm: ArmStats, today: ArmStats) -> list[Mark]:
        absolute, loss, false, lowest = self.pass_marks
        runs = [arm.recall(False, r) for r in arm.runs()]
        recalls = f"{percent(arm.recall(False))}, today {percent(today.recall(False))}"
        shares = f"{percent(arm.false_share(True))}, today {percent(today.false_share(True))}"
        return [
            Mark(
                absolute,
                spread(arm.recall(False), runs),
                lambda k, c: arm.recall(k, None, c),
                MIN_RECALL,
                True,
                percent,
            ),
            Mark(
                loss,
                recalls,
                lambda k, c: arm.recall(k, None, c) - today.recall(not k, None, c),
                -MAX_LOSS,
                True,
                points,
                relative=True,
            ),
            Mark(
                false,
                shares,
                lambda k, c: arm.false_share(k, None, c) - today.false_share(not k, None, c),
                MAX_FALSE,
                False,
                points,
                relative=True,
            ),
            Mark(
                lowest,
                f"lowest {percent(min(runs, default=0))}",
                lambda k, c: min(arm.recall(k, r, c) for r in arm.runs()),
                MIN_RUN,
                True,
                percent,
            ),
        ]
