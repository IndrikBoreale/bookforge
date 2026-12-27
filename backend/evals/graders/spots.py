"""Craft findings and timeline conflicts: planted places found by quote plus category, for a
contradiction also by the figure it is about."""

from app.craft.service import Finding, anchor
from app.timeline.models import StateConflict
from evals.cases import Contradiction, Weakness, span
from evals.graders.matching import MAX_QUOTE_WORDS, Grade, Planted, Report, grade_places


def _label(category: str, quote: str, comment: str) -> str:
    return f"{category}: „{quote.strip()}“ {' '.join(comment.split())[:160]}"


def _place(text: str, quote: str) -> tuple[int, int] | None:
    if len(quote.split()) > MAX_QUOTE_WORDS:
        return None
    spot = anchor(text, quote)
    return None if spot is None else (spot[0], spot[0] + spot[1])


def grade_craft(text: str, planted: list[Weakness], findings: list[Finding]) -> Grade:
    reports = [
        Report(_label(f.category, f.quote, f.comment), _place(text, f.quote), f.category)
        for f in findings
    ]
    places = [Planted(w.id, span(text, w), frozenset(w.categories)) for w in planted]
    return grade_places(places, reports)


def grade_timeline(
    text: str,
    planted: list[Contradiction],
    conflicts: list[StateConflict],
    aliases: dict[str, list[str]] | None = None,
) -> Grade:
    """`aliases`: other names of the figures, from the Story Bible of the case."""
    known = aliases or {}
    places = [
        Planted(
            c.id,
            span(text, c),
            frozenset(c.categories),
            tuple(n for name in [c.entity, *c.also] for n in [name, *known.get(name, [])]),
        )
        for c in planted
    ]
    reports = [
        Report(
            _label(c.category, c.quote, f"{c.entity}: {c.explanation}"),
            _place(text, c.quote),
            c.category,
            c.entity,
        )
        for c in conflicts
    ]
    return grade_places(places, reports)
