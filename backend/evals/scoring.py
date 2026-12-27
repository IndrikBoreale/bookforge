"""Figures per arm, and pass marks that are decided in code.

Doubtful matches (graders) are counted twice: once against an arm, once for it. If a pass mark
gives the same result both ways it is passed or failed, otherwise the owner has to look.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from evals.graders.matching import Grade
from evals.wire import OK

PASS, FAIL, LOOK, INCOMPLETE = "pass", "FAIL", "look by hand", "incomplete"
# Rounding of a share must not decide a pass mark
EPSILON = 1e-9


@dataclass(frozen=True)
class Criterion:
    arm: str
    name: str
    value: str
    state: str


@dataclass(frozen=True)
class Graded:
    case: str
    run: int
    grade: Grade
    status: str = OK


@dataclass
class ArmStats:
    """All graded answers of one arm. `kind`: count doubtful matches in favour of the arm."""

    arm: str
    rows: list[Graded] = field(default_factory=list)
    missing: int = 0  # answers that never came (errors of the API)

    def runs(self) -> list[int]:
        return sorted({r.run for r in self.rows})

    def _rows(self, run: int | None, cases: Callable[[str], bool]) -> list[Graded]:
        return [r for r in self.rows if run in (None, r.run) and cases(r.case)]

    def recall(
        self, kind: bool, run: int | None = None, cases: Callable[[str], bool] = lambda c: True
    ) -> float:
        rows = self._rows(run, cases)
        found = sum(len(r.grade.found) for r in rows)
        if kind:
            found += sum(len(r.grade.doubtful_ids) for r in rows)
        expected = sum(r.grade.expected for r in rows)
        return found / expected if expected else 0.0

    def false_alarms(
        self, kind: bool, run: int | None = None, cases: Callable[[str], bool] = lambda c: True
    ) -> int:
        rows = self._rows(run, cases)
        count = sum(len(r.grade.false_alarms) for r in rows)
        if not kind:
            count += sum(len({said for _id, said in r.grade.doubtful}) for r in rows)
        return count

    def false_share(self, kind: bool, run: int | None = None) -> float:
        """Share of the reported items that are false alarms."""
        false = self.false_alarms(kind, run)
        found = sum(len(r.grade.found) for r in self._rows(run, lambda c: True))
        return false / (false + found) if false + found else 0.0

    def critical_missed(self, kind: bool) -> list[str]:
        missed = []
        for r in self.rows:
            for fact in r.grade.critical_missed:
                if not (kind and fact in r.grade.doubtful_ids):
                    missed.append(f"{r.case}/{fact} (run {r.run})")
        return missed

    def invalid(self) -> list[Graded]:
        return [r for r in self.rows if r.status != OK]


def decide(arm: ArmStats, today: ArmStats, check: Callable[[bool], bool]) -> str:
    """`check(kind)`: with the doubtful matches for (True) or against (False) the candidate."""
    if arm.missing or today.missing or not arm.rows:
        return INCOMPLETE
    worst, best = check(False), check(True)
    if worst and best:
        return PASS
    return LOOK if worst or best else FAIL


def percent(value: float) -> str:
    return f"{value * 100:.1f} %"


def spread(value: float, runs: list[float]) -> str:
    """A share with the lowest and highest run."""
    if not runs:
        return "–"
    return f"{percent(value)} (runs {percent(min(runs))} to {percent(max(runs))})"


def counts(total: int, runs: list[int]) -> str:
    return f"{total} (per run {', '.join(str(r) for r in runs)})"
