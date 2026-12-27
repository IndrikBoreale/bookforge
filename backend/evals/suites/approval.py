"""Key facts in the summary an approval stores (app/generation/approval.py)."""

from typing import Any

from app.generation import approval
from evals.arms import OPUS_55, SONNET_55, SONNET_56, Arm
from evals.cases import Case
from evals.graders import facts
from evals.graders.matching import Grade
from evals.scoring import EPSILON, ArmStats, Criterion, decide, spread
from evals.suites.base import GradedSuite

MIN_FACTS = 0.95


class ApprovalSuite(GradedSuite):
    """The whole shared call runs as shipped, with the timeline, tracking and relationship
    parts. Graded is the summary: it is what every later chapter gets as its memory."""

    name = "approval"
    stage = 2
    title = "Key facts kept by the approval call"
    section = "approval"
    profile = "approval_analysis"
    arms = [
        Arm(SONNET_55, "low", output=2500),
        Arm(SONNET_56, "low", output=2500),
        Arm(OPUS_55, "low", output=2500),
    ]
    limit_usd = 1.5
    ceiling = 12000
    pass_marks = [
        "every critical fact in every run",
        "at least 95 % of all facts",
    ]

    def call(self, slug: str, case: Case) -> str:
        return approval.analyse(slug, case.number)

    def grade(self, case: Case, result: Any) -> Grade:
        return facts.grade(case.book.approval or [], result or "")

    def judge(self, arm: ArmStats, today: ArmStats) -> list[Criterion]:
        missed = arm.critical_missed(False)
        shown = f"missed {len(missed)}: {', '.join(missed[:5])}" if missed else "none missed"
        share = spread(arm.recall(False), [arm.recall(False, r) for r in arm.runs()])
        # These pass marks do not depend on today's arm, so its gaps do not matter
        states = [
            decide(arm, arm, lambda k: not arm.critical_missed(k)),
            decide(arm, arm, lambda k: arm.recall(k) + EPSILON >= MIN_FACTS),
        ]
        return [
            Criterion(arm.arm, mark, value, state)
            for mark, value, state in zip(self.pass_marks, [shown, share], states, strict=True)
        ]

    def details(self, stats: list[ArmStats]) -> list[str]:
        """Today's arm against the same marks: a mark it misses itself says little."""
        return [""] + [
            f"- today ({c.arm}), {c.name}: {c.value}, {c.state}"
            for c in self.judge(stats[0], stats[0])
        ]
