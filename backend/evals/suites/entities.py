"""Entity extraction after a draft (app/generation/extract.py)."""

from typing import Any

from app.bible import store as bible
from app.bible.models import Entity
from app.generation import extract
from evals.arms import HAIKU_55, SONNET_55, Arm
from evals.cases import Case
from evals.graders import entities as grader
from evals.graders.matching import Grade
from evals.scoring import EPSILON, ArmStats, Criterion, decide, percent, spread
from evals.suites.base import GradedSuite

MIN_RECALL, MAX_LOSS, MAX_FALSE, MIN_RUN = 0.95, 0.02, 0.05, 0.90


class EntitySuite(GradedSuite):
    name = "entities"
    stage = 2
    title = "Names and terms of a chapter for the Story Bible"
    section = "entities"
    profile = "entity_extraction"
    arms = [Arm(SONNET_55, "low", output=1500), Arm(HAIKU_55, "medium", output=2500)]
    limit_usd = 1.0
    ceiling = 8000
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

    def judge(self, arm: ArmStats, today: ArmStats) -> list[Criterion]:
        def recall(kind: bool) -> float:
            return arm.recall(kind) + EPSILON

        runs = [arm.recall(False, r) for r in arm.runs()]
        checks = [
            (spread(arm.recall(False), runs), lambda k: recall(k) >= MIN_RECALL),
            (
                f"today {percent(today.recall(False))}",
                lambda k: recall(k) >= today.recall(not k) - MAX_LOSS,
            ),
            (
                f"{percent(arm.false_share(True))}, today {percent(today.false_share(True))}",
                lambda k: arm.false_share(k) <= today.false_share(not k) + MAX_FALSE + EPSILON,
            ),
            (
                f"lowest {percent(min(runs, default=0))}",
                lambda k: min(arm.recall(k, r) for r in arm.runs()) + EPSILON >= MIN_RUN,
            ),
        ]
        return [
            Criterion(arm.arm, mark, value, decide(arm, today, check))
            for mark, (value, check) in zip(self.pass_marks, checks, strict=True)
        ]
