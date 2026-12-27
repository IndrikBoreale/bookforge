"""What a suite is, and the shape the four batch suites of stage 2 share."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.errors import AppError
from app.llm.tasks import error_code
from evals import arms as arm_tools
from evals import basis, doubtful, wire
from evals import cases as case_tools
from evals.arms import Arm
from evals.cases import Case
from evals.graders.matching import Grade
from evals.rundir import RunDir
from evals.runner import Item
from evals.scoring import (
    TOO_MANY_LEFT_OUT,
    ArmStats,
    Criterion,
    Graded,
    Mark,
    counts,
    judge,
    left_out,
    spread,
)


@dataclass
class Result:
    criteria: list[Criterion] = field(default_factory=list)
    details: list[str] = field(default_factory=list)  # Markdown lines below the table
    notices: list[str] = field(default_factory=list)  # what has to be read before the table
    open: int = 0  # questions about the answers the owner has not answered


class Suite(ABC):
    name: ClassVar[str]
    stage: ClassVar[int]
    title: ClassVar[str]
    section: ClassVar[str]  # section of a case file that makes it a case of this suite
    arms: ClassVar[list[Arm]]  # the first one is what the app ships today
    runs: ClassVar[int] = 1
    limit_usd: ClassVar[float]
    batch: ClassVar[bool] = False
    pass_marks: ClassVar[list[str]]

    @abstractmethod
    def items(self, cases: list[Case], run_id: str) -> list[Item]:
        """Every request of the suite, built by the app's own functions."""

    @abstractmethod
    def evaluate(self, run: RunDir, cases: list[Case]) -> Result: ...

    def worth_asking_again(self, run: RunDir, cases: list[Case]) -> list[str]:
        """Answers that hold up the comparison and that `resume` may ask for once more."""
        return []

    def item(self, key: str, params: dict[str, Any], output: int) -> Item:
        return Item(key, params, output, self.batch)


def key_of(arm: str, case: str, run: int) -> str:
    return f"{arm}/{case}/{run}"


class ModelSuite(Suite):
    """Compares models on one app function with one call profile."""

    profile: ClassVar[str]

    def create(self, case: Case) -> str:
        return case_tools.create_project(case)

    @abstractmethod
    def call(self, slug: str, case: Case) -> Any:
        """Runs the app function; returns what it made of Claude's answer."""

    def items(self, cases: list[Case], run_id: str) -> list[Item]:
        found = []
        for case in cases:
            slug = self.create(case)
            for arm in self.arms:
                with arm_tools.use(self.profile, arm):
                    params = wire.capture(lambda s=slug, c=case: self.call(s, c))
                arm_tools.check(params, arm)
                found.append((case, arm, params))
        # Run by run, so a run that stops early has compared the arms on the same cases
        return [
            self.item(key_of(arm.name, case.id, run), params, arm.output)
            for run in range(1, self.runs + 1)
            for case, arm, params in found
        ]

    def read(self, text: str, case: Case) -> Any:
        """The stored answer through the app's own code; raises if the app rejects it."""
        with wire.replay(text):
            return self.call(case.id, case)

    def usable(self, run: RunDir, key: str, case: Case) -> bool:
        """Whether an answer that came is one the app can work with."""
        answer = run.answers[key]
        if answer.status != wire.OK:
            return False
        try:
            self.read(answer.text, case)
        except wire.NoSecondAnswer:
            return False
        except AppError as exc:
            if error_code(exc).startswith("project."):
                raise  # The case is not set up: that says nothing about the answer
            return False
        return True

    def worth_asking_again(self, run: RunDir, cases: list[Case]) -> list[str]:
        """Unusable answers of today's arm, each only once: they take a chapter out of the
        comparison for every candidate. The projects of the cases have to be there."""
        today, done = self.arms[0].name, run.asked_again()
        keys = {
            key_of(today, case.id, number): case
            for case in cases
            for number in range(1, self.runs + 1)
        }
        there = [k for k in keys if k in run.answers and run.answers[k].status != wire.ERROR]
        return [k for k in there if k not in done and not self.usable(run, k, keys[k])]


class GradedSuite(ModelSuite):
    """Stage 2: a grader with expected results, several runs over the Batch API."""

    batch = True
    runs = 3
    # Whether something Claude reported beyond the expected is a false alarm
    reports: ClassVar[bool] = True
    question_help: ClassVar[str] = ""  # more lines for the top of doubtful.yaml

    @abstractmethod
    def grade(self, case: Case, result: Any) -> Grade:
        """`result` is None if there is no usable answer."""

    @abstractmethod
    def meaning(self, case: Case, expected: str) -> str:
        """An expected item in words, for the owner who decides a doubtful match."""

    @abstractmethod
    def marks(self, arm: ArmStats, today: ArmStats) -> list[Mark]:
        """The pass marks of the spec with the figures of `arm`, in the order of `pass_marks`."""

    def mark_cases(self, mark: Mark, cases: list[Case]) -> Sequence[str]:
        """The cases a mark is about."""
        return [c.id for c in cases]

    def judge(self, arm: ArmStats, today: ArmStats, cases: list[Case]) -> list[Criterion]:
        return [
            judge(mark, arm, today, self.mark_cases(mark, cases)) for mark in self.marks(arm, today)
        ]

    def details(self, stats: list[ArmStats], cases: list[Case]) -> list[str]:
        return []

    def decide(
        self, case: Case, result: Any, grade: Grade, answers: dict[str, str]
    ) -> tuple[Grade, list[doubtful.Question]]:
        """The questions about one answer, and the grade with what the owner said to them."""
        scope = basis.case_hash(case)
        questions = {
            pair: doubtful.Question(case.id, pair[0], self.meaning(case, pair[0]), pair[1], scope)
            for pair in grade.doubtful
        }
        decided = doubtful.apply(grade, questions, answers, self.reports)
        return decided, list(questions.values())

    def _graded(
        self, run: RunDir, key: str, case: Case, number: int, answers: dict[str, str]
    ) -> tuple[Graded, list[doubtful.Question]] | None:
        answer = run.answers.get(key)
        if answer is None or answer.status == wire.ERROR:
            return None
        status, result = answer.status, None
        if status == wire.OK:
            try:
                result = self.read(answer.text, case)
            except (AppError, wire.NoSecondAnswer):
                status = wire.INVALID
        grade, questions = self.decide(case, result, self.grade(case, result), answers)
        return Graded(case.id, number, grade, status), questions

    def stats(self, run: RunDir, cases: list[Case]) -> list[ArmStats]:
        """The graded answers, with the owner's decisions; writes down what is still open."""
        for case in cases:
            self.create(case)
        answers, asked, found = doubtful.read(run.path), [], []
        for arm in self.arms:
            stats = ArmStats(arm.name)
            for number in range(1, self.runs + 1):
                for case in cases:
                    key = key_of(arm.name, case.id, number)
                    graded = self._graded(run, key, case, number, answers)
                    if graded is None:
                        stats.missing += 1
                        continue
                    stats.rows.append(graded[0])
                    asked += graded[1]
            found.append(stats)
        doubtful.write(run.path, asked, self.question_help)
        return found

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        stats = self.stats(run, cases)
        result = Result(notices=gaps(run, stats[0], [c.id for c in cases]))
        result.open = sum(s.open() for s in stats)
        for arm in stats[1:]:
            result.criteria += self.judge(arm, stats[0], cases)
        extra = self.details(stats, cases)
        result.details = [*figures(stats), *extra, *look_at(stats)]
        return result


def gaps(run: RunDir, today: ArmStats, cases: list[str]) -> list[str]:
    """What the comparison with today's arm does without."""
    lines = []
    if gone := left_out(today, cases):
        text = f"Today's arm has no usable answer for {', '.join(gone)}."
        if len(gone) < TOO_MANY_LEFT_OUT:
            text += " These chapters are left out of the comparisons with it, for both arms."
        else:
            text += " That is too much to leave out: comparisons with it stay incomplete."
        lines.append(f"{text} `resume` asks once more for such an answer, if the limit allows.")
    if again := sorted(run.asked_again()):
        lines.append(
            f"Asked a second time, because the first answer was no use: {', '.join(again)}."
        )
    return lines


def figures(stats: list[ArmStats]) -> list[str]:
    """Recall and false alarms per arm, with the spread across the runs."""
    lines = ["| Arm | Found | False alarms | Unusable answers | Missing |", "|---|---|---|---|---|"]
    for s in stats:
        recall = spread(s.recall(False), [s.recall(False, r) for r in s.runs()])
        false = counts(s.false_alarms(True), [s.false_alarms(True, r) for r in s.runs()])
        lines.append(f"| {s.arm} | {recall} | {false} | {len(s.unusable())} | {s.missing} |")
    return lines


def look_at(stats: list[ArmStats]) -> list[str]:
    """Everything a person may want to check, per arm. As long as questions are open only their
    number: which arm they are about could influence the answers."""
    waiting = sum(s.open() for s in stats)
    lines = ["", f"{waiting} questions are open in {doubtful.FILE}."] if waiting else []

    def missed(row: Graded) -> list[str]:
        return [m for m in row.grade.missed if m not in row.grade.doubtful_ids]

    for s in stats:
        blocks: list[tuple[str, Callable[[Graded], list[str]]]] = [
            ("Unusable answers", lambda r: [] if r.status == wire.OK else [r.status]),
            ("Decided by you", lambda r: [] if waiting else r.grade.decided),
            ("Missed", missed),
            ("False alarms", lambda r: r.grade.false_alarms),
            ("Notes", lambda r: r.grade.notes),
        ]
        for title, pick in blocks:
            rows = [f"- {r.case}, run {r.run}: {entry}" for r in s.rows for entry in pick(r)]
            if rows:
                lines += ["", f"### {s.arm}: {title}", "", *rows]
    return lines
