"""Comparing names, wordings and places in a text."""

import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

_ARTICLES = {"der", "die", "das", "den", "dem", "des", "the", "ein", "eine", "a", "an"}
NEAR_CHARS = 250


@dataclass
class Grade:
    """One answer against what was expected."""

    found: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)
    false_alarms: list[str] = field(default_factory=list)
    # (expected, what Claude said): the expected one is in `missed` as well
    doubtful: list[tuple[str, str]] = field(default_factory=list)
    critical_missed: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def expected(self) -> int:
        return len(self.found) + len(self.missed)

    @property
    def doubtful_ids(self) -> set[str]:
        return {expected for expected, _said in self.doubtful}


def plain(text: str) -> str:
    """Lower case, one space between words, no punctuation, `ß` as `ss`."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


def name_key(name: str) -> str:
    words = plain(name).split()
    while len(words) > 1 and words[0] in _ARTICLES:
        words = words[1:]
    return " ".join(words)


def same_name(a: Iterable[str], b: Iterable[str]) -> bool:
    return bool({name_key(n) for n in a} & {name_key(n) for n in b})


def similar_name(a: Iterable[str], b: Iterable[str]) -> bool:
    """A shared word of four letters or more: maybe the same, maybe a relative."""

    def words(names: Iterable[str]) -> set[str]:
        return {w for n in names for w in name_key(n).split() if len(w) >= 4}

    return bool(words(a) & words(b))


def overlaps(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def near(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] + NEAR_CHARS and b[0] < a[1] + NEAR_CHARS


@dataclass(frozen=True)
class Planted:
    """Something put into a text on purpose."""

    id: str
    place: tuple[int, int]
    categories: frozenset[str]


@dataclass(frozen=True)
class Report:
    """Something Claude reported about a text; `place` is None if its quote is not there."""

    label: str
    place: tuple[int, int] | None
    category: str


def grade_places(
    planted: list[Planted],
    reports: list[Report],
    hint: Callable[[Planted, Report], bool] = lambda planted, report: False,
) -> Grade:
    """Found: the report's quote lies in the planted place and its category is accepted.
    Doubtful: only one of the two fits, or `hint` sees a connection. A report that is neither
    is a false alarm. Several reports of one planted place are fine."""
    grade = Grade()
    found: set[str] = set()
    maybe: list[tuple[str, str]] = []
    for report in reports:
        same_place = [p for p in planted if report.place and overlaps(p.place, report.place)]
        sure = [p for p in same_place if report.category in p.categories]
        if sure:
            found |= {p.id for p in sure}
            continue
        close = same_place or [
            p
            for p in planted
            if report.category in p.categories
            and ((report.place and near(p.place, report.place)) or hint(p, report))
        ]
        if close:
            maybe += [(p.id, report.label) for p in close]
        else:
            grade.false_alarms.append(report.label)
    for p in planted:
        (grade.found if p.id in found else grade.missed).append(p.id)
    grade.doubtful = [(i, said) for i, said in maybe if i not in found]
    return grade
