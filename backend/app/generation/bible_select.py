"""The Bible entries a chapter prompt needs, instead of the whole Bible (context budget).

An entry goes in when it is marked "always include", was introduced in this chapter, or its
name, an alias or a longer part of a multi-word name appears in the chapter's plan text
(title, notes, scene plan, outline, clarifications, end of the previous chapter). Matching
is case-insensitive at a word start, so inflected forms ("Annas") count. The result keeps
the Bible's order, so the same plan always gives the same text and the prompt cache holds.

A Bible whose full text stays under FULL_BIBLE_CHARS goes in whole: the saving would be
small and the model sees everything, as before."""

import re

from app.bible.models import Entity

FULL_BIBLE_CHARS = 8000
# Parts of a multi-word name that count on their own ("Weber" in "Kommissar Weber")
NAME_PART_MIN = 4


def _keys(entity: Entity) -> list[str]:
    names = [entity.name, *entity.aliases]
    parts = [p for n in names if " " in n for p in n.split() if len(p) >= NAME_PART_MIN]
    return [k.casefold() for k in [*names, *parts]]


def mentioned(entity: Entity, text: str) -> bool:
    """Whether a name of `entity` starts a word in `text` (already casefolded)."""
    return any(re.search(r"(?<!\w)" + re.escape(key), text) for key in _keys(entity))


def select(entities: list[Entity], plan_text: str, number: int) -> list[Entity]:
    text = plan_text.casefold()
    return [
        e for e in entities if e.always_include or e.first_chapter == number or mentioned(e, text)
    ]
