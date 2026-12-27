"""What a suite is, and the shape the four batch suites of stage 2 share."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar

from app.errors import AppError
from evals import arms as arm_tools
from evals import cases as case_tools
from evals import doubtful, wire
from evals.arms import Arm
from evals.cases import Case
from evals.graders.matching import Grade
from evals.rundir import RunDir
from evals.runner import Item
from evals.scoring import ArmStats, Criterion, Graded, Mark, counts, judge, spread


@dataclass
class Result:
    criteria: list[Criterion] = field(default_factory=list)
    details: list[str] = field(default_factory=list)  # Markdown lines below the table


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


class GradedSuite(ModelSuite):
    """Stage 2: a grader with expected results, several runs over the Batch API."""

    batch = True
    runs = 3
    # Whether something Claude reported beyond the expected is a false alarm
    reports: ClassVar[bool] = True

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

    def _graded(self, run: RunDir, arm: Arm, case: Case, number: int) -> Graded | None:
        answer = run.answers.get(key_of(arm.name, case.id, number))
        if answer is None or answer.status == wire.ERROR:
            return None
        status, result = answer.status, None
        if status == wire.OK:
            try:
                result = self.read(answer.text, case)
            except (AppError, wire.NoSecondAnswer):
                status = wire.INVALID
        return Graded(case.id, number, self.grade(case, result), status)

    def stats(self, run: RunDir, cases: list[Case]) -> list[ArmStats]:
        """The graded answers, with the owner's decisions; writes down what is still open."""
        for case in cases:
            self.create(case)
        by_id = {c.id: c for c in cases}
        answers, questions, found = doubtful.read(run.path), [], []
        for arm in self.arms:
            stats = ArmStats(arm.name)
            for number in range(1, self.runs + 1):
                for case in cases:
                    graded = self._graded(run, arm, case, number)
                    if graded is None:
                        stats.missing += 1
                        continue
                    grade = doubtful.apply(graded.grade, case.id, answers, self.reports)
                    questions += [(case.id, *pair) for pair in graded.grade.doubtful]
                    stats.rows.append(Graded(case.id, number, grade, graded.status))
            found.append(stats)
        doubtful.write(
            run.path,
            [
                doubtful.Question(case, expected, self.meaning(by_id[case], expected), said)
                for case, expected, said in questions
            ],
        )
        return found

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        stats = self.stats(run, cases)
        result = Result()
        for arm in stats[1:]:
            result.criteria += self.judge(arm, stats[0], cases)
        extra = self.details(stats, cases)
        result.details = [*figures(stats), *extra, *look_at(stats)]
        return result


def figures(stats: list[ArmStats]) -> list[str]:
    """Recall and false alarms per arm, with the spread across the runs."""
    lines = ["| Arm | Found | False alarms | Unusable answers | Missing |", "|---|---|---|---|---|"]
    for s in stats:
        recall = spread(s.recall(False), [s.recall(False, r) for r in s.runs()])
        false = counts(s.false_alarms(True), [s.false_alarms(True, r) for r in s.runs()])
        lines.append(f"| {s.arm} | {recall} | {false} | {len(s.unusable())} | {s.missing} |")
    return lines


def look_at(stats: list[ArmStats]) -> list[str]:
    """Everything a person may want to check, per arm."""
    lines = []
    for s in stats:
        blocks: list[tuple[str, Callable[[Graded], list[str]]]] = [
            ("Unusable answers", lambda r: [] if r.status == wire.OK else [r.status]),
            (
                f"Doubtful, decide them in {doubtful.FILE}",
                lambda r: [f"{e} ← {said}" for e, said in r.grade.doubtful],
            ),
            ("Missed", lambda r: r.grade.missed),
            ("False alarms", lambda r: r.grade.false_alarms),
            ("Notes", lambda r: r.grade.notes),
        ]
        for title, pick in blocks:
            rows = [f"- {r.case}, run {r.run}: {entry}" for r in s.rows for entry in pick(r)]
            if rows:
                lines += ["", f"### {s.arm}: {title}", "", *rows]
    return lines
