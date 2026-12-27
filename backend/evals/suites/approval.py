"""Key facts in the summary an approval stores (app/generation/approval.py).

The word grader does not decide here. What it does not find is a question in doubtful.yaml, and
because a false sentence can have the right words, the owner reads every summary against the list
of facts (approval.md) and signs it off there. Only then is there a verdict."""

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from typing import Any

from pydantic import BaseModel

from app.generation import approval
from evals import basis, doubtful
from evals.arms import OPUS_55, SONNET_55, SONNET_56, Arm
from evals.cases import Case, Fact
from evals.doubtful import FILE as QUESTIONS
from evals.doubtful import YES, Question
from evals.graders import facts
from evals.graders.matching import Grade
from evals.rundir import RunDir
from evals.scoring import (
    FAIL,
    INCOMPLETE,
    LOOK,
    PASS,
    TOO_MANY_LEFT_OUT,
    ArmStats,
    Criterion,
    Graded,
    Mark,
    counts,
    left_out,
    number,
    percent,
    spread,
)
from evals.suites.base import GradedSuite, Result, key_of

MIN_FACTS = 0.95
PARTS_FILE = "parts.md"
SHEET_FILE = "approval.md"
# Parts of the shared call later chapters are built on. The relationships are only shown: a
# chapter may well leave them as they were.
NEEDED = ("timeline", "tracking")
SHOWN = (*NEEDED, "relations")
GUARD = "timeline and tracking parts wherever today's arm delivers them"
# The question that signs a summary off, next to those about single facts
READ = "read"
NOTICE = (
    "The grader only compares words. A false sentence can have all the right ones, so read every"
    f" summary in {SHEET_FILE} against the list of facts. Your answers in {QUESTIONS} decide."
)
_HELP = f"""\
#
# Questions about a single fact: yes if the summary states it, also in other words.
# Questions about a whole summary: read it in {SHEET_FILE}. Answer yes if everything marked as found
# is there and right, else name the facts that are not, by their short names: ilja-fliegt, funken
"""


@dataclass
class Approved:
    summary: str
    parts: dict[str, str] = field(default_factory=dict)  # JSON of every part with content


@dataclass(frozen=True)
class Sheet:
    """One summary as the owner reads it."""

    case: str
    label: str
    done: Approved
    found: list[str]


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


def labels(run: RunDir, keys: list[str]) -> dict[str, str]:
    """A name per answer that says nothing about its arm and stays the same in every report."""

    def order(key: str) -> str:
        return hashlib.sha256(f"{run.meta['id']} {key}".encode()).hexdigest()

    found: dict[str, str] = {}
    count: dict[str, int] = {}
    for key in sorted(keys, key=order):
        case = key.split("/")[1]
        count[case] = count.get(case, 0) + 1
        found[key] = f"{case.split('-')[0]}-{count[case]:02}"
    return found


class ApprovalSuite(GradedSuite):
    """The whole shared call runs as shipped. The summary is judged, because it is what every
    later chapter gets as its memory; of the other parts only whether they are there."""

    name = "approval"
    stage = 2
    title = "Key facts kept by the approval call"
    section = "approval"
    profile = "approval_analysis"
    reports = False
    question_help = _HELP
    arms = [
        Arm(SONNET_55, "low", output=2500),
        Arm(SONNET_56, "low", output=2500),
        Arm(OPUS_55, "low", output=2500),
    ]
    limit_usd = 5.0
    pass_marks = [
        "every critical fact in every run",
        f"at least {MIN_FACTS * 100:.0f} % of all facts",
    ]

    def __init__(self) -> None:
        self._label = ""
        self._labels: dict[str, str] = {}
        self._sheets: list[Sheet] = []

    def call(self, slug: str, case: Case) -> Approved:
        summary = approval.analyse(slug, case.number)
        found = {key: _part(approval.take(slug, case.number, key)) for key in SHOWN}
        return Approved(summary, {key: text for key, text in found.items() if text})

    def grade(self, case: Case, result: Any) -> Grade:
        wanted = case.book.approval or []
        if result is None:
            return facts.none_of(wanted)
        grade = facts.grade(wanted, result.summary)
        grade.parts = {key: key in result.parts for key in SHOWN}
        return grade

    def meaning(self, case: Case, expected: str) -> str:
        return next(f.fact for f in case.book.approval or [] if f.id == expected)

    def _graded(
        self, run: RunDir, key: str, case: Case, number: int, answers: dict[str, str]
    ) -> tuple[Graded, list[Question]] | None:
        self._label = self._labels[key]
        return super()._graded(run, key, case, number, answers)

    def decide(
        self, case: Case, result: Any, grade: Grade, answers: dict[str, str]
    ) -> tuple[Grade, list[Question]]:
        if result is None:
            return grade, []
        # An answer holds for this summary only: another one may say more in another sentence
        label, summary = self._label, result.summary
        scope = f"{basis.case_hash(case)}\n{summary}"
        self._sheets.append(Sheet(case.id, label, result, list(grade.found)))
        grade.doubtful = [(e, f"summary {label}: {said}") for e, said in grade.doubtful]
        single = {
            pair: Question(case.id, pair[0], self.meaning(case, pair[0]), pair[1], scope)
            for pair in grade.doubtful
        }
        decided = doubtful.apply(grade, single, answers, self.reports)
        read = Question(
            case.id,
            READ,
            f"Everything marked as found in summary {label} is there and right",
            f"summary {label}, marked as found: {', '.join(grade.found) or 'nothing'}",
            scope,
        )
        questions = [*single.values(), read]
        return _signed_off(decided, answers.get(read.id, ""), case.book.approval or []), questions

    def marks(self, arm: ArmStats, today: ArmStats) -> list[Mark]:
        lost = {k: [case for case, _text in arm.critical_missed(k)] for k in (True, False)}

        def missed(_cases: object) -> str:
            texts = [text for _case, text in arm.critical_missed(False)]
            return f"missed {len(texts)}: {', '.join(texts[:5])}" if texts else "none missed"

        def share(_cases: object) -> str:
            return spread(arm.recall(False), [arm.recall(False, r) for r in arm.runs()])

        return [
            Mark(
                self.pass_marks[0],
                missed,
                lambda k, c: sum(lost[k].count(case) for case in c),
                0,
                False,
                number,
                plain=True,
            ),
            Mark(
                self.pass_marks[1],
                share,
                lambda k, c: arm.recall(k, None, c),
                MIN_FACTS,
                True,
                percent,
                plain=True,
            ),
        ]

    def _marked(self, arm: ArmStats, today: ArmStats, cases: list[Case]) -> list[Criterion]:
        """The two marks of the spec. While a question is open nothing is decided, in neither
        direction, and there is no figure to be misled by."""
        found = super().judge(arm, today, cases)
        if not arm.open():
            return found
        value = f"{arm.open()} questions open, see {SHEET_FILE} and {QUESTIONS}"
        return [c if c.state == INCOMPLETE else replace(c, value=value, state=LOOK) for c in found]

    def judge(self, arm: ArmStats, today: ArmStats, cases: list[Case]) -> list[Criterion]:
        return [*self._marked(arm, today, cases), self._guard(arm, today, cases)]

    @staticmethod
    def _guard(arm: ArmStats, today: ArmStats, cases: list[Case]) -> Criterion:
        gone = left_out(today, [c.id for c in cases])
        before = {(r.case, r.run): r.grade.parts for r in today.rows if r.case not in gone}
        lost = [
            f"{r.case} {key} (run {r.run})"
            for r in arm.rows
            for key in NEEDED
            if before.get((r.case, r.run), {}).get(key) and not r.grade.parts.get(key)
        ]
        state = FAIL if lost else PASS
        if arm.missing or today.missing or len(gone) >= TOO_MANY_LEFT_OUT:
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
            for c in self._marked(stats[0], stats[0], cases)
        ]
        return [*lines, f"- the other parts, to look through: {PARTS_FILE}"]

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        keys = [
            key_of(arm.name, case.id, number)
            for arm in self.arms
            for case in cases
            for number in range(1, self.runs + 1)
        ]
        self._labels, self._sheets = labels(run, keys), []
        result = super().evaluate(run, cases)
        result.notices.insert(0, NOTICE)
        self._sheets.sort(key=lambda sheet: sheet.label)
        texts = {SHEET_FILE: side_by_side(cases, self._sheets), PARTS_FILE: parts(self._sheets)}
        for name, text in texts.items():
            (run.path / name).write_text(text, "utf-8", newline="\n")
        return result


def _signed_off(grade: Grade, answer: str, wanted: list[Fact]) -> Grade:
    """`answer`: yes, or the facts that only seemed to be found. Anything else, also a name that
    is no fact of the case, leaves the question open."""
    if answer == YES:
        return replace(grade, decided=[*grade.decided, "yes: read"])
    wrong = {word for word in re.split(r"[\s,;]+", answer) if word}
    if not wrong or not wrong <= {f.id for f in wanted}:
        return replace(grade, open=grade.open + 1)
    critical = [f.id for f in wanted if f.critical and f.id in wrong]
    return replace(
        grade,
        found=[f for f in grade.found if f not in wrong],
        missed=[*grade.missed, *sorted(wrong - set(grade.missed))],
        critical_missed=list(dict.fromkeys([*grade.critical_missed, *critical])),
        decided=[*grade.decided, f"not there or not right: {', '.join(sorted(wrong))}"],
    )


def side_by_side(cases: list[Case], sheets: list[Sheet]) -> str:
    """Per chapter the facts and then every summary with what the grader takes for found."""
    lines = ["# Summaries against the facts", "", NOTICE, "", "No summary says which arm wrote it."]
    for case in cases:
        wanted = case.book.approval or []
        lines += ["", f"## {case.id}: {case.book.title}", ""]
        lines += [f"- `{f.id}`{' **critical**' if f.critical else ''}: {f.fact}" for f in wanted]
        for sheet in (s for s in sheets if s.case == case.id):
            asked = [f"`{f.id}`" for f in wanted if f.id not in sheet.found]
            found = [f"`{f.id}`" for f in wanted if f.id in sheet.found]
            lines += ["", f"### Summary {sheet.label}", ""]
            lines += [f"> {line}".rstrip() for line in sheet.done.summary.splitlines()]
            lines += ["", f"- marked as found, check them: {', '.join(found) or 'nothing'}"]
            lines.append(f"- asked in {QUESTIONS}: {', '.join(asked) or 'nothing'}")
    return "\n".join(lines) + "\n"


def parts(sheets: list[Sheet]) -> str:
    lines = ["# Other parts of the approval answers", "", "Not graded. Look through them."]
    for sheet in sheets:
        for key, text in sheet.done.parts.items():
            lines += ["", f"## {sheet.label}: {key}", "", "```json", text, "```"]
    return "\n".join(lines) + "\n"
