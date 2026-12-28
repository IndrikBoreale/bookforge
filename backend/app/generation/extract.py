"""What the pipeline takes from a finished chapter: Bible suggestions and the summary."""

from typing import Literal

from pydantic import BaseModel

from app.bible import store as bible
from app.bible.models import Entity, EntityCreate
from app.chapters import store as chapters
from app.errors import AppError
from app.generation import context
from app.generation.prompts import T
from app.genres import service as genres
from app.llm import client as llm
from app.llm import profiles
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.projects import store as projects


class _Entity(BaseModel):
    type: Literal["character", "place", "organization", "item", "term"]
    name: str
    aliases: list[str]
    description: str


class _Entities(BaseModel):
    entities: list[_Entity]


ENTITY_SCHEMA = strict_schema(_Entities)
# Ceilings sized by the answer, not the API default (16000). Only generated tokens are
# billed; the ceiling stops a runaway answer. Thinking counts towards it.
ENTITIES_MAX_TOKENS = 16_000  # a few dozen short entries, and thinking at medium effort
SUMMARY_MAX_TOKENS = 6000  # 120 to 220 words plus key facts


def _suggestions(slug: str, number: int) -> list[Entity]:
    return [
        e for e in bible.list_entities(slug) if e.status == "proposed" and e.first_chapter == number
    ]


def extract_entities(slug: str, number: int) -> int:
    """Create new names from the chapter as Bible suggestions. They replace the old,
    unconfirmed ones of this chapter because the text is new; a failed call keeps those."""
    project = projects.get_project(slug)
    t = T[project.language]
    # The old suggestions are left out, else Claude would not propose them again
    old = {e.id for e in _suggestions(slug, number)}
    prompt = "\n\n".join(
        [
            f"## {t['bible']}\n\n{context.bible_text(slug, project.language, without=old)}",
            f"## {t['chapter'].format(number=number)}\n\n{chapters.current_content(slug, number)}",
            genres.bible_section(project),
            t["extract_task"].format(number=number),
        ]
    )
    result = complete_model(
        _Entities,
        profile="entity_extraction",
        system=t["extract_system"],
        prompt=prompt,
        max_tokens=ENTITIES_MAX_TOKENS,
    )
    for entity in _suggestions(slug, number):  # Read again: one may be confirmed by now
        bible.delete_entity(slug, entity.id)
    rejected = bible.rejected_names(slug)
    created = 0
    for entity in result.entities:
        if entity.name.casefold() in rejected:
            continue
        try:
            bible.create_entity(
                slug,
                EntityCreate(**entity.model_dump(), first_chapter=number, status="proposed"),
            )
            created += 1
        except (AppError, ValueError):
            # Name conflict or invalid entry (e.g. an empty name): the existing entry wins.
            continue
    return created


def chapter_summary(slug: str, number: int, lang: str) -> str:
    """The chapter's summary that later chapters (and volumes) get as memory."""
    t = T[lang]
    return llm.complete(
        system=t["summary_system"],
        prompt="\n\n".join(
            [
                f"## {t['chapter'].format(number=number)}\n\n"
                f"{chapters.current_content(slug, number)}",
                t["summary_task"].format(number=number),
            ]
        ),
        max_tokens=SUMMARY_MAX_TOKENS,
        **profiles.kwargs("chapter_summary"),
    )
