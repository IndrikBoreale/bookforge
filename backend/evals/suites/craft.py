"""Craft review of a chapter (app/craft/service.py)."""

from typing import Any

from app.craft import service as craft
from evals.arms import OPUS_55, SONNET_56, Arm
from evals.cases import Case, Contradiction, Weakness
from evals.graders import spots
from evals.graders.matching import Grade
from evals.scoring import ArmStats, Mark, number, percent, points
from evals.suites.base import GradedSuite

MAX_LOSS, MAX_MORE_FALSE = 0.05, 1.10


def by_kind(
    stats: list[ArmStats], planted: dict[str, list[Weakness] | list[Contradiction]]
) -> list[str]:
    """How many of the subtle and of the plain planted items were found. Also used by the
    timeline suite."""
    lines = [""]
    for s in stats:
        for subtle, title in ((False, "plain"), (True, "subtle")):
            wanted = {
                (case, p.id) for case, items in planted.items() for p in items if p.subtle is subtle
            }
            found = sum(1 for r in s.rows for i in r.grade.found if (r.case, i) in wanted)
            total = len(wanted) * len(s.runs())
            lines.append(f"- {s.arm}: found {found} of {total} {title} ones")
    return lines


def recall_mark(name: str, arm: ArmStats, today: ArmStats) -> Mark:
    """Also used by the timeline suite."""
    return Mark(
        name,
        f"{percent(arm.recall(False))}, today {percent(today.recall(False))}",
        lambda k, c: arm.recall(k, None, c) - today.recall(not k, None, c),
        -MAX_LOSS,
        True,
        points,
        relative=True,
    )


class CraftSuite(GradedSuite):
    name = "craft"
    stage = 2
    title = "Planted weaknesses in the craft review"
    section = "craft"
    profile = "craft"
    arms = [Arm(OPUS_55, "medium", output=4500), Arm(SONNET_56, "medium", output=4500)]
    limit_usd = 6.0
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

    def meaning(self, case: Case, expected: str) -> str:
        weakness = next(w for w in case.book.craft or [] if w.id == expected)
        return f"{'/'.join(weakness.categories)}: „{weakness.start}“ {weakness.note}"

    def marks(self, arm: ArmStats, today: ArmStats) -> list[Mark]:
        return [
            recall_mark(self.pass_marks[0], arm, today),
            Mark(
                self.pass_marks[1],
                f"{arm.false_alarms(True)}, today {today.false_alarms(True)}; above the allowed",
                lambda k, c: (
                    arm.false_alarms(k, None, c)
                    - today.false_alarms(not k, None, c) * MAX_MORE_FALSE
                ),
                0,
                False,
                number,
                relative=True,
            ),
        ]

    def details(self, stats: list[ArmStats], cases: list[Case]) -> list[str]:
        return by_kind(stats, {c.id: c.book.craft or [] for c in cases})
