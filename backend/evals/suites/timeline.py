"""Contradictions between a chapter and the recorded state (app/timeline/service.py)."""

from typing import Any

from app.timeline import service as timeline
from app.timeline.models import StateConflict
from evals.arms import OPUS_55, SONNET_56, Arm
from evals.cases import Case
from evals.graders import spots
from evals.graders.matching import Grade
from evals.rundir import RunDir
from evals.scoring import EPSILON, ArmStats, Criterion, counts, decide, percent
from evals.suites.base import GradedSuite, Result

MAX_LOSS, MAX_FALSE_ON_CLEAN = 0.05, 1


class TimelineSuite(GradedSuite):
    name = "timeline"
    stage = 2
    title = "Planted contradictions in the timeline check"
    section = "timeline"
    profile = "timeline_check"
    arms = [Arm(OPUS_55, "medium", output=2000), Arm(SONNET_56, "medium", output=2000)]
    limit_usd = 2.5
    ceiling = 8000
    pass_marks = [
        "recall at most 5 points below today",
        "at most 1 false alarm on the clean chapters, all runs together",
    ]

    def __init__(self) -> None:
        self._clean: set[str] = set()

    def call(self, slug: str, case: Case) -> list[StateConflict]:
        return timeline.check(slug, case.number).conflicts

    def grade(self, case: Case, result: Any) -> Grade:
        grade = spots.grade_timeline(case.text, case.book.timeline or [], result or [])
        if result is None:
            # On a clean chapter "no answer" would look like the right answer
            grade.false_alarms.append("no usable answer")
        return grade

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        self._clean = {c.id for c in cases if not c.book.timeline}
        return super().evaluate(run, cases)

    def clean(self, case: str) -> bool:
        return case in self._clean

    def judge(self, arm: ArmStats, today: ArmStats) -> list[Criterion]:
        runs = [arm.false_alarms(True, r, self.clean) for r in arm.runs()]
        checks = [
            (
                f"{percent(arm.recall(False))}, today {percent(today.recall(False))}",
                lambda k: arm.recall(k) + EPSILON >= today.recall(not k) - MAX_LOSS,
            ),
            (
                counts(sum(runs), runs),
                lambda k: arm.false_alarms(k, None, self.clean) <= MAX_FALSE_ON_CLEAN,
            ),
        ]
        return [
            Criterion(arm.arm, mark, value, decide(arm, today, check))
            for mark, (value, check) in zip(self.pass_marks, checks, strict=True)
        ]

    def details(self, stats: list[ArmStats]) -> list[str]:
        lines = [""]
        for s in stats:
            runs = [s.false_alarms(True, r, self.clean) for r in s.runs()]
            lines.append(f"- {s.arm}: {counts(sum(runs), runs)} false alarms on clean chapters")
        return lines
