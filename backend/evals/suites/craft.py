"""Craft review of a chapter (app/craft/service.py)."""

from dataclasses import replace
from typing import Any

from app.craft import service as craft
from evals.arms import OPUS_55, SONNET_56, Arm
from evals.cases import Case, Contradiction, Weakness
from evals.graders import spots
from evals.graders.matching import Grade
from evals.scoring import INFO, ArmStats, Criterion, Mark, number, percent, points
from evals.suites.base import GradedSuite

# Pass marks of the spec. The names below follow these values, so a change is made here (and in
# the README and the spec).
MAX_LOSS, MAX_MORE_FALSE = 0.10, 1.10
# False: the false alarms are only shown. A chapter may have weaknesses nobody planted.
FALSE_ALARMS_DECIDE = False


def by_kind(
    stats: list[ArmStats], planted: dict[str, list[Weakness] | list[Contradiction]]
) -> list[str]:
    """How many of the subtle and of the plain planted items were found, and which of the
    arguable ones were not. Also used by the timeline suite."""
    lines = [""]
    items = [(case, p) for case, found in planted.items() for p in found]
    for s in stats:
        for subtle, title in ((False, "plain"), (True, "subtle")):
            wanted = {(case, p.id) for case, p in items if p.subtle is subtle}
            found = sum(1 for r in s.rows for i in r.grade.found if (r.case, i) in wanted)
            total = len(wanted) * len(s.runs())
            lines.append(f"- {s.arm}: found {found} of {total} {title} ones")
        wanted = {(case, p.id) for case, p in items if p.arguable}
        missed = [
            f"{r.case}/{i} (run {r.run})"
            for r in s.rows
            for i in r.grade.missed
            if (r.case, i) in wanted and i not in r.grade.doubtful_ids
        ]
        if wanted:
            listed = f": {', '.join(missed)}" if missed else ""
            total = len(wanted) * len(s.runs())
            lines.append(f"- {s.arm}: missed {len(missed)} of {total} arguable ones{listed}")
    return lines


def recall_name(loss: float) -> str:
    return f"recall at most {loss * 100:.0f} points below today"


def recall_mark(name: str, loss: float, arm: ArmStats, today: ArmStats) -> Mark:
    """Also used by the timeline suite."""
    return Mark(
        name,
        lambda c: (
            f"{percent(arm.recall(False, None, c))}, today {percent(today.recall(False, None, c))}"
        ),
        lambda k, c: arm.recall(k, None, c) - today.recall(not k, None, c),
        -loss,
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
        recall_name(MAX_LOSS),
        f"at most {(MAX_MORE_FALSE - 1) * 100:.0f} % more false alarms than today",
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
            recall_mark(self.pass_marks[0], MAX_LOSS, arm, today),
            Mark(
                self.pass_marks[1],
                lambda c: (
                    f"{arm.false_alarms(True, None, c)}, today"
                    f" {today.false_alarms(True, None, c)}; above the allowed"
                ),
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

    def judge(self, arm: ArmStats, today: ArmStats, cases: list[Case]) -> list[Criterion]:
        recall, false = super().judge(arm, today, cases)
        if not FALSE_ALARMS_DECIDE:
            false = replace(false, state=INFO)
        return [recall, false]

    def details(self, stats: list[ArmStats], cases: list[Case]) -> list[str]:
        return by_kind(stats, {c.id: c.book.craft or [] for c in cases})
