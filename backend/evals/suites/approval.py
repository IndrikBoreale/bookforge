"""Key facts in the summary an approval stores (app/generation/approval.py)."""

import json
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel

from app.generation import approval
from evals.arms import OPUS_55, SONNET_55, SONNET_56, Arm
from evals.cases import Case
from evals.graders import facts
from evals.graders.matching import Grade
from evals.rundir import RunDir
from evals.scoring import (
    FAIL,
    INCOMPLETE,
    PASS,
    ArmStats,
    Criterion,
    Graded,
    Mark,
    counts,
    number,
    percent,
    spread,
)
from evals.suites.base import GradedSuite, Result

MIN_FACTS = 0.95
PARTS_FILE = "parts.md"
# Parts of the shared call later chapters are built on. The relationships are only shown: a
# chapter may well leave them as they were.
NEEDED = ("timeline", "tracking")
SHOWN = (*NEEDED, "relations")
GUARD = "timeline and tracking parts wherever today's arm delivers them"


@dataclass
class Approved:
    summary: str
    parts: dict[str, str] = field(default_factory=dict)  # JSON of every part with content


def _filled(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_filled(v) for v in value.values())
    if isinstance(value, list):
        return any(_filled(v) for v in value)
    return bool(value)


def _part(answer: BaseModel | None) -> str:
    """The JSON of a part, "" if it is missing, unreadable or has nothing in it."""
    data = answer.model_dump() if answer is not None else {}
    return json.dumps(data, ensure_ascii=False, indent=1) if _filled(data) else ""


class ApprovalSuite(GradedSuite):
    """The whole shared call runs as shipped. The summary is graded, because it is what every
    later chapter gets as its memory; of the other parts only whether they are there."""

    name = "approval"
    stage = 2
    title = "Key facts kept by the approval call"
    section = "approval"
    profile = "approval_analysis"
    reports = False
    arms = [
        Arm(SONNET_55, "low", output=2500),
        Arm(SONNET_56, "low", output=2500),
        Arm(OPUS_55, "low", output=2500),
    ]
    limit_usd = 5.0
    pass_marks = [
        "every critical fact in every run",
        "at least 95 % of all facts",
    ]

    def __init__(self) -> None:
        self._at = ""
        self._read: list[tuple[str, Approved]] = []

    def _graded(self, run: RunDir, arm: Arm, case: Case, number: int) -> Graded | None:
        self._at = f"{case.id}, {arm.name}, run {number}"
        return super()._graded(run, arm, case, number)

    def call(self, slug: str, case: Case) -> Approved:
        summary = approval.analyse(slug, case.number)
        found = {key: _part(approval.take(slug, case.number, key)) for key in SHOWN}
        return Approved(summary, {key: text for key, text in found.items() if text})

    def grade(self, case: Case, result: Any) -> Grade:
        done: Approved = result or Approved("")
        self._read.append((self._at, done))
        grade = facts.grade(case.book.approval or [], done.summary)
        grade.parts = {key: key in done.parts for key in SHOWN}
        return grade

    def meaning(self, case: Case, expected: str) -> str:
        return next(f.fact for f in case.book.approval or [] if f.id == expected)

    def marks(self, arm: ArmStats, today: ArmStats) -> list[Mark]:
        missed = [text for _case, text in arm.critical_missed(False)]
        shown = f"missed {len(missed)}: {', '.join(missed[:5])}" if missed else "none missed"
        lost = {k: [case for case, _text in arm.critical_missed(k)] for k in (True, False)}
        return [
            Mark(
                self.pass_marks[0],
                shown,
                lambda k, c: sum(lost[k].count(case) for case in c),
                0,
                False,
                number,
                strict=True,
            ),
            Mark(
                self.pass_marks[1],
                spread(arm.recall(False), [arm.recall(False, r) for r in arm.runs()]),
                lambda k, c: arm.recall(k, None, c),
                MIN_FACTS,
                True,
                percent,
            ),
        ]

    def judge(self, arm: ArmStats, today: ArmStats, cases: list[Case]) -> list[Criterion]:
        return [*super().judge(arm, today, cases), self._guard(arm, today)]

    @staticmethod
    def _guard(arm: ArmStats, today: ArmStats) -> Criterion:
        before = {(r.case, r.run): r.grade.parts for r in today.rows}
        lost = [
            f"{r.case} {key} (run {r.run})"
            for r in arm.rows
            for key in NEEDED
            if before.get((r.case, r.run), {}).get(key) and not r.grade.parts.get(key)
        ]
        state = FAIL if lost else PASS
        if arm.missing or today.missing or today.unusable():
            state = INCOMPLETE
        shown = f"missing {len(lost)}: {', '.join(lost[:5])}" if lost else "none missing"
        return Criterion(arm.arm, GUARD, shown, state)

    def details(self, stats: list[ArmStats], cases: list[Case]) -> list[str]:
        """How often each part had content, and today's arm against the marks that do not need
        it: a mark it misses itself says little."""
        lines = [""]
        for s in stats:
            for key in SHOWN:
                runs = [
                    sum(1 for r in s.rows if r.run == n and r.grade.parts.get(key))
                    for n in s.runs()
                ]
                lines.append(f"- {s.arm}: {key} in {counts(sum(runs), runs)} of {len(s.rows)}")
        lines += [
            f"- today ({c.arm}), {c.name}: {c.value}, {c.state}"
            for c in super().judge(stats[0], stats[0], cases)
        ]
        return [*lines, f"- the parts themselves, to look through: {PARTS_FILE}"]

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        self._read = []
        result = super().evaluate(run, cases)
        blocks = ["# Other parts of the approval answers", "", "Not graded. Look through them."]
        for at, done in sorted(self._read, key=lambda row: row[0]):
            for key, text in done.parts.items():
                blocks += ["", f"## {at}: {key}", "", "```json", text, "```"]
        (run.path / PARTS_FILE).write_text("\n".join(blocks) + "\n", "utf-8", newline="\n")
        return result
