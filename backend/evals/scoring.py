"""Figures per arm, and pass marks that are decided in code.

Two doubts are taken into account before a mark counts as met or missed:

- Doubtful matches (graders) are counted once against the candidate and once for it.
- The cases are a small sample. The interval shows how the figure moves when the cases are drawn
  again at random. The case is the unit: three runs of one chapter are not three chapters.

If the mark lies inside, the owner has to look. That is the normal outcome of a close result.
"""

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from evals.graders.matching import Grade
from evals.wire import OK

# "no gross loss found" and not "pass": a set of this size cannot show that there is none
PASS, FAIL, LOOK, INCOMPLETE = "no gross loss found", "FAIL", "look by hand", "incomplete"
INFO = "for information"
# Chapters today's arm has no usable answer for are left out of a comparison. From this many on
# there is not enough left of it.
TOO_MANY_LEFT_OUT = 3
# Rounding of a share must not decide a pass mark
EPSILON = 1e-9
DRAWS, SEED = 1000, 32
CONFIDENCE = 0.95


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
class _Counts:
    found: int = 0
    maybe: int = 0  # expected ones that are only doubtful
    expected: int = 0
    false: int = 0
    said: int = 0  # doubtful reports

    def add(self, grade: Grade) -> None:
        self.found += len(grade.found)
        self.maybe += len(grade.doubtful_ids)
        self.expected += grade.expected
        self.false += len(grade.false_alarms)
        self.said += len({said for _id, said in grade.doubtful})


@dataclass
class ArmStats:
    """All graded answers of one arm. `kind`: count doubtful matches in favour of the arm.
    `cases` may name a case several times (a drawn sample); None: every case once."""

    arm: str
    rows: list[Graded] = field(default_factory=list)
    missing: int = 0  # answers that never came (errors of the API)
    _cells: dict[tuple[str, int | None], _Counts] = field(default_factory=dict)

    def runs(self) -> list[int]:
        return sorted({r.run for r in self.rows})

    def cases(self) -> list[str]:
        return list(dict.fromkeys(r.case for r in self.rows))

    def unusable(self) -> list[Graded]:
        return [r for r in self.rows if r.status != OK]

    def _of(self, cases: Sequence[str] | None, run: int | None) -> list[_Counts]:
        if not self._cells:
            for r in self.rows:
                for key in ((r.case, r.run), (r.case, None)):
                    self._cells.setdefault(key, _Counts()).add(r.grade)
        names = self.cases() if cases is None else cases
        return [self._cells[(c, run)] for c in names if (c, run) in self._cells]

    def recall(
        self, kind: bool, run: int | None = None, cases: Sequence[str] | None = None
    ) -> float:
        cells = self._of(cases, run)
        expected = sum(c.expected for c in cells)
        found = sum(c.found + (c.maybe if kind else 0) for c in cells)
        return found / expected if expected else 0.0

    def false_alarms(
        self, kind: bool, run: int | None = None, cases: Sequence[str] | None = None
    ) -> int:
        return sum(c.false + (0 if kind else c.said) for c in self._of(cases, run))

    def false_share(
        self, kind: bool, run: int | None = None, cases: Sequence[str] | None = None
    ) -> float:
        """Share of the reported items that are false alarms."""
        false = self.false_alarms(kind, run, cases)
        found = sum(c.found for c in self._of(cases, run))
        return false / (false + found) if false + found else 0.0

    def open(self) -> int:
        """Questions the owner has not answered yet."""
        return sum(r.grade.open for r in self.rows)

    def critical_missed(self, kind: bool) -> list[tuple[str, str]]:
        """(case, "fact (run n)") of every critical fact that is not there."""
        return [
            (r.case, f"{r.case}/{fact} (run {r.run})")
            for r in self.rows
            for fact in r.grade.critical_missed
            if not (kind and fact in r.grade.doubtful_ids)
        ]


Measure = Callable[[bool, Sequence[str]], float]


@dataclass(frozen=True)
class Mark:
    """A pass mark: `measure(kind, cases)` has to stay at or above `bound` (`at_least`) or at
    or below it. A relative one compares with today's arm, `measure` is then the difference."""

    name: str
    shown: Callable[[Sequence[str]], str]  # the figures behind it, for the report
    measure: Measure
    bound: float
    at_least: bool
    show: Callable[[float], str]
    relative: bool = False
    # A mark about these very cases ("at most 1", "9 of 12"): the plain count decides it, and the
    # interval is only shown
    plain: bool = False

    def met(self, value: float) -> bool:
        if self.at_least:
            return value + EPSILON >= self.bound
        return value - EPSILON <= self.bound


def interval(measure: Measure, cases: Sequence[str]) -> tuple[float, float]:
    """95 % interval over the cases, with the doubtful matches at their worst and best. The
    seed is fixed: the same answers always give the same verdict."""
    rng = random.Random(SEED)
    lows, highs = [], []
    for _ in range(DRAWS):
        drawn = rng.choices(cases, k=len(cases))
        values = [measure(False, drawn), measure(True, drawn)]
        lows.append(min(values))
        highs.append(max(values))
    tail = (1 - CONFIDENCE) / 2
    return sorted(lows)[int(tail * DRAWS)], sorted(highs)[int((1 - tail) * DRAWS) - 1]


def unseen(cases: int) -> float:
    """If all of `cases` agree the interval has no width. Up to this share of chapters could
    still behave differently without one of them showing up here (95 % confidence)."""
    return 1 - (1 - CONFIDENCE) ** (1 / cases)


def left_out(today: ArmStats, cases: Sequence[str]) -> list[str]:
    """The cases without a usable answer of today's arm. Counted as empty they would lower the
    bar for the candidate."""
    gone = {r.case for r in today.unusable()}
    return [c for c in cases if c in gone]


def judge(mark: Mark, arm: ArmStats, today: ArmStats, cases: Sequence[str]) -> Criterion:
    note = ""
    if mark.relative and (gone := left_out(today, cases)):
        cases = [c for c in cases if c not in gone]
        note = f"; without {', '.join(gone)}: no usable answer of today's arm"
        if len(gone) >= TOO_MANY_LEFT_OUT:
            return Criterion(arm.arm, mark.name, note.removeprefix("; "), INCOMPLETE)
    if arm.missing or not arm.rows or not cases or (mark.relative and today.missing):
        return Criterion(arm.arm, mark.name, "answers missing" + note, INCOMPLETE)
    worst, best = mark.measure(False, cases), mark.measure(True, cases)
    low, high = interval(mark.measure, cases)
    kind = f"{CONFIDENCE:.0%} interval" + (", for information," if mark.plain else "")
    value = f"{mark.shown(cases)}; {kind} {mark.show(low)} to {mark.show(high)}"
    if high - low < EPSILON:
        value += f" (all {len(cases)} cases agree)"
    values = (worst, best) if mark.plain else (low, high, worst, best)
    inside = {mark.met(v) for v in values}
    if inside == {True}:
        state = PASS
    elif inside == {False}:
        state = FAIL
    else:
        state = LOOK
        if mark.met(worst) != mark.met(best):
            value += "; hangs on doubtful matches"
        else:
            reached = "reached" if mark.met(best) else "missed"
            value += f"; mark {reached}, but inside the interval"
    return Criterion(arm.arm, mark.name, value + note, state)


def percent(value: float) -> str:
    return f"{value * 100:.1f} %"


def points(value: float) -> str:
    return f"{value * 100:+.1f} points"


def number(value: float) -> str:
    return f"{value:.1f}".removesuffix(".0")


def spread(value: float, runs: list[float]) -> str:
    """A share with the lowest and highest run."""
    if not runs:
        return "–"
    return f"{percent(value)} (runs {percent(min(runs))} to {percent(max(runs))})"


def counts(total: int, runs: list[int]) -> str:
    return f"{total} (per run {', '.join(str(r) for r in runs)})"
