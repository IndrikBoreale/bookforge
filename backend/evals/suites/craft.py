"""Craft review of a chapter (app/craft/service.py)."""

from typing import Any

from app.craft import service as craft
from evals.arms import OPUS_55, SONNET_56, Arm
from evals.cases import Case
from evals.graders import spots
from evals.graders.matching import Grade
from evals.scoring import EPSILON, ArmStats, Criterion, decide, percent
from evals.suites.base import GradedSuite

MAX_LOSS, MAX_MORE_FALSE = 0.05, 1.10


class CraftSuite(GradedSuite):
    name = "craft"
    stage = 2
    title = "Planted weaknesses in the craft review"
    section = "craft"
    profile = "craft"
    arms = [Arm(OPUS_55, "medium", output=4500), Arm(SONNET_56, "medium", output=4500)]
    limit_usd = 3.0
    ceiling = 12000
    pass_marks = [
        "recall at most 5 points below today",
        "at most 10 % more false alarms than today",
    ]

    def call(self, slug: str, case: Case) -> list[craft.Finding]:
        review = craft.run_review(slug, case.number).review
        assert review is not None
        return review.findings

    def grade(self, case: Case, result: Any) -> Grade:
        return spots.grade_craft(case.text, case.book.craft or [], result or [])

    def judge(self, arm: ArmStats, today: ArmStats) -> list[Criterion]:
        checks = [
            (
                f"{percent(arm.recall(False))}, today {percent(today.recall(False))}",
                lambda k: arm.recall(k) + EPSILON >= today.recall(not k) - MAX_LOSS,
            ),
            (
                f"{arm.false_alarms(True)}, today {today.false_alarms(True)}",
                lambda k: (
                    arm.false_alarms(k) <= today.false_alarms(not k) * MAX_MORE_FALSE + EPSILON
                ),
            ),
        ]
        return [
            Criterion(arm.arm, mark, value, decide(arm, today, check))
            for mark, (value, check) in zip(self.pass_marks, checks, strict=True)
        ]
