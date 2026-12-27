"""Craft findings and timeline conflicts: planted places found by quote plus category."""

from app.craft.service import Finding, anchor
from app.timeline.models import StateConflict
from evals.cases import Contradiction, Weakness, span
from evals.graders.matching import Grade, Planted, Report, grade_places, same_name


def _planted(text: str, spots: list[Weakness] | list[Contradiction]) -> list[Planted]:
    return [Planted(s.id, span(text, s), frozenset(s.categories)) for s in spots]


def _label(category: str, quote: str, comment: str) -> str:
    return f"{category}: „{quote.strip()}“ {' '.join(comment.split())[:160]}"


def grade_craft(text: str, planted: list[Weakness], findings: list[Finding]) -> Grade:
    reports = [
        Report(
            _label(f.category, f.quote, f.comment),
            None if f.offset is None else (f.offset, f.offset + f.length),
            f.category,
        )
        for f in findings
    ]
    return grade_places(_planted(text, planted), reports)


def grade_timeline(
    text: str, planted: list[Contradiction], conflicts: list[StateConflict]
) -> Grade:
    """A conflict that quotes another place is doubtful if it names the same figure and fits the
    category: a contradiction may show in more than one sentence."""
    entity = {p.id: p.entity for p in planted}
    said = {}
    reports = []
    for c in conflicts:
        spot = anchor(text, c.quote)
        label = _label(c.category, c.quote, c.explanation)
        said[label] = c.entity
        place = None if spot is None else (spot[0], spot[0] + spot[1])
        reports.append(Report(label, place, c.category))

    def same_figure(p: Planted, report: Report) -> bool:
        return same_name([entity[p.id]], [said[report.label]])

    return grade_places(_planted(text, planted), reports, same_figure)
