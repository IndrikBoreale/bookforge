"""Which of Claude's note phrases the author sees: none that names somebody, none that only
comments on the rating (#527)."""

import re

from app.bible.models import Entity
from app.content_notes.models import CATEGORIES, Category, ChapterRating, RatingAnswer
from app.content_notes.rating import NOTE_LEVEL

# Parts of a character's name that count on their own; shorter ones are mostly particles
NAME_PART_MIN = 3


def of_answer(answer: RatingAnswer, levels: dict[Category, int]) -> list[str]:
    """One phrase per category the chapter really shows, in the order of the categories. The
    others say what is missing, or ask for a text."""
    phrases: dict[Category, str] = {}
    for item in answer.notes:
        if item.note.strip() and levels.get(item.category, 0) >= NOTE_LEVEL:
            phrases.setdefault(item.category, item.note.strip())
    return [phrases[c] for c in CATEGORIES if c in phrases]


def _names(entity: Entity) -> set[str]:
    """What gives a character, place or group away. Items, terms and the other aliases are often
    everyday words ("settlement", "axe")."""
    if entity.type in ("place", "organization"):
        return {entity.name}
    if entity.type != "character":
        return set()
    names = {entity.name, *entity.aliases}
    parts = {part for name in names for part in name.split()}
    return names | {p for p in parts if len(p) >= NAME_PART_MIN and p[0].isupper()}


def shown(rating: ChapterRating, entities: list[Entity]) -> list[str]:
    """The stored phrases without names from the Story Bible, also as genitive. Checked when
    shown, so it holds for older ratings and entries added later, too."""
    if max(rating.levels.values(), default=0) < NOTE_LEVEL:
        return []
    names = "|".join(re.escape(n) for e in entities for n in _names(e))
    if not names:
        return rating.notes
    named = re.compile(rf"(?<!\w)(?:{names})(?:['’]?s|['’])?(?!\w)")
    return [n for n in rating.notes if not named.search(n)]
