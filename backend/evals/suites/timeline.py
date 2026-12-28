"""Contradictions between a chapter and the recorded state (app/timeline/service.py)."""

from collections.abc import Sequence
from typing import Any

from app.timeline import service as timeline
from app.timeline.models import StateConflict
from evals.arms import OPUS_55, SONNET_56, Arm
from evals.cases import Case
from evals.graders import spots
from evals.graders.matching import Grade
from evals.scoring import (
    INCOMPLETE,
    LOOK,
    PASS,
    TOO_MANY_LEFT_OUT,
    ArmStats,
    Criterion,
    Mark,
    counts,
    left_out,
    number,
)
from evals.suites.base import GradedSuite
from evals.suites.craft import by_kind, recall_mark, recall_name

# Pass marks of the spec; the name of the first one follows its value
MAX_LOSS = 0.10
MAX_FALSE_ON_CLEAN = 1
# Not a pass mark of the spec: more false alarms than today only call for a look
WATCH = "false alarms on the chapters with contradictions not above today"


def _clean(cases: list[Case]) -> list[str]:
    return [c.id for c in cases if not c.book.timeline]


def _planted(cases: list[Case]) -> list[str]:
    return [c.id for c in cases if c.book.timeline]


class TimelineSuite(GradedSuite):
    name = "timeline"
    stage = 2
    title = "Planted contradictions in the timeline check"
    section = "timeline"
    profile = "timeline_check"
    arms = [Arm(OPUS_55, "medium", output=2000), Arm(SONNET_56, "medium", output=2000)]
    limit_usd = 6.0
    pass_marks = [
        recall_name(MAX_LOSS),
        "at most 1 false alarm on the clean chapters, all runs together",
    ]

    def call(self, slug: str, case: Case) -> list[StateConflict]:
        return timeline.check(slug, case.number).conflicts

    def grade(self, case: Case, result: Any) -> Grade:
        aliases = {b.name: b.aliases for b in case.book.bible}
        planted = case.book.timeline or []
        grade = spots.grade_timeline(case.text, planted, result or [], aliases)
        if result is None:
            # On a clean chapter "no answer" would look like the right answer
            grade.false_alarms.append("no usable answer")
        return grade

    def meaning(self, case: Case, expected: str) -> str:
        c = next(c for c in case.book.timeline or [] if c.id == expected)
        return f"{'/'.join(c.categories)}, {c.entity}: „{c.start}“ {c.note}"

    def mark_cases(self, mark: Mark, cases: list[Case]) -> Sequence[str]:
        return _planted(cases) if mark.relative else _clean(cases)

    def marks(self, arm: ArmStats, today: ArmStats) -> list[Mark]:
        def on_clean(cases: Sequence[str]) -> str:
            runs = [arm.false_alarms(True, r, cases) for r in arm.runs()]
            return counts(sum(runs), runs)

        return [
            recall_mark(self.pass_marks[0], MAX_LOSS, arm, today),
            Mark(
                self.pass_marks[1],
                on_clean,
                lambda k, c: arm.false_alarms(k, None, c),
                MAX_FALSE_ON_CLEAN,
                False,
                number,
                plain=True,
            ),
        ]

    def judge(self, arm: ArmStats, today: ArmStats, cases: list[Case]) -> list[Criterion]:
        planted, gone = _planted(cases), left_out(today, _planted(cases))
        planted = [c for c in planted if c not in gone]
        own, before = (s.false_alarms(True, None, planted) for s in (arm, today))
        state = PASS if own <= before else LOOK
        if arm.missing or today.missing or len(gone) >= TOO_MANY_LEFT_OUT:
            state = INCOMPLETE
        watch = Criterion(arm.arm, WATCH, f"{own}, today {before}", state)
        return [*super().judge(arm, today, cases), watch]

    def details(self, stats: list[ArmStats], cases: list[Case]) -> list[str]:
        lines = by_kind(stats, {c.id: c.book.timeline or [] for c in cases})
        for s in stats:
            for title, names in (("clean", _clean(cases)), ("other", _planted(cases))):
                runs = [s.false_alarms(True, r, names) for r in s.runs()]
                lines.append(f"- {s.arm}: {counts(sum(runs), runs)} false alarms, {title} chapters")
        return lines
