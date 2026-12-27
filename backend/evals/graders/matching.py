"""Comparing names, wordings and places in a text."""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field

_ARTICLES = {"der", "die", "das", "den", "dem", "des", "the", "ein", "eine", "a", "an"}
_NUMBERS = (
    "null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf",
    "zero one two three four five six seven eight nine ten eleven twelve",
)
_DIGITS = {word: str(n) for words in _NUMBERS for n, word in enumerate(words.split())}
NEAR_CHARS = 250
# A longer quote does not point at a place any more (the prompts ask for 20 to 25 words)
MAX_QUOTE_WORDS = 40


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
    # Other parts of the same answer (approval): whether there was anything in them
    parts: dict[str, bool] = field(default_factory=dict)
    # Questions about this answer: how many are open, and what the owner decided
    open: int = 0
    decided: list[str] = field(default_factory=list)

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
    """Without what stands in brackets, "Ring zwei" as "ring 2"."""
    words = plain(re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", name).strip() or name).split()
    words = [_DIGITS.get(w, w) for w in words]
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
    # Names of the figure a contradiction is about; empty: the figure does not matter
    figures: tuple[str, ...] = ()


@dataclass(frozen=True)
class Report:
    """Something Claude reported about a text; `place` is None if its quote is not there or
    too long to mean a place."""

    label: str
    place: tuple[int, int] | None
    category: str
    figure: str = ""


def _same_figure(planted: Planted, report: Report) -> bool:
    names = [report.figure]
    return same_name(names, planted.figures) or similar_name(names, planted.figures)


def _certain(planted: Planted, report: Report) -> bool:
    return (
        report.place is not None
        and overlaps(planted.place, report.place)
        and report.category in planted.categories
        and (not planted.figures or _same_figure(planted, report))
    )


def _possible(planted: Planted, report: Report) -> bool:
    if report.place is not None and overlaps(planted.place, report.place):
        return True
    if report.category not in planted.categories:
        return False
    if report.place is None or near(planted.place, report.place):
        return True
    # A contradiction may show in more than one sentence
    return bool(planted.figures) and _same_figure(planted, report)


def grade_places(planted: list[Planted], reports: list[Report]) -> Grade:
    """Found: the report's quote lies in the planted place, its category is accepted and it
    names the right figure. Doubtful: only a part of that fits. A report that fits nothing is
    a false alarm. Several reports of one planted place are fine."""
    grade = Grade()
    found: set[str] = set()
    maybe: list[tuple[str, str]] = []
    for report in reports:
        sure = {p.id for p in planted if _certain(p, report)}
        if sure:
            found |= sure
            continue
        close = [p for p in planted if _possible(p, report)]
        if close:
            maybe += [(p.id, report.label) for p in close]
        else:
            grade.false_alarms.append(report.label)
    for p in planted:
        (grade.found if p.id in found else grade.missed).append(p.id)
    grade.doubtful = [(i, said) for i, said in maybe if i not in found]
    return grade
