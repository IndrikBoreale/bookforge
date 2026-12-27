"""What the two suites of stage 3 share: one answer per arm, compared by the owner."""

from abc import abstractmethod
from dataclasses import dataclass, field
from typing import ClassVar

from app.errors import AppError
from evals import wire
from evals.cases import Case
from evals.rundir import RunDir
from evals.scoring import INCOMPLETE, LOOK, Criterion
from evals.suites.base import ModelSuite, Result, key_of


@dataclass(frozen=True)
class Sheet:
    """What the rating page shows about a case besides the two texts."""

    task: list[tuple[str, str]]  # heading and text
    before: str = ""
    after: str = ""


@dataclass
class Texts:
    """The answers of a run as the app would show them, per (arm, case)."""

    found: dict[tuple[str, str], str] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


class BlindSuite(ModelSuite):
    stage = 3
    # A candidate has to be as good or better in this share of the cases (9 of 12, 6 of 8)
    min_share: ClassVar[float] = 0.75

    @abstractmethod
    def sheet(self, case: Case) -> Sheet: ...

    def texts(self, run: RunDir, cases: list[Case]) -> Texts:
        result = Texts()
        for case in cases:
            self.create(case)
            for arm in self.arms:
                answer = run.answers.get(key_of(arm.name, case.id, 1))
                status = answer.status if answer else "missing"
                if answer is not None and status == wire.OK:
                    try:
                        result.found[(arm.name, case.id)] = self.read(answer.text, case)
                        continue
                    except (AppError, wire.NoSecondAnswer):
                        status = "invalid"
                result.problems.append(f"- {arm.name}, {case.id}: {status}")
        return result

    def evaluate(self, run: RunDir, cases: list[Case]) -> Result:
        from evals import blind

        texts = self.texts(run, cases)
        result = Result(details=texts.problems)
        if run.missing([key_of(a.name, c.id, 1) for a in self.arms for c in cases]):
            state, value = INCOMPLETE, "answers missing"
        else:
            blind.write(run, self, cases, texts)
            state, value = LOOK, "waits for your ratings: `blind`, then `score`"
        result.criteria = [
            Criterion(arm.name, mark, value, state)
            for arm in self.arms[1:]
            for mark in self.pass_marks
        ]
        return result
