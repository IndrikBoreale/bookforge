from typing import Literal

from pydantic import BaseModel, Field

from app.bible.models import EntityType

AppendixSection = Literal["characters", "places", "glossary"]

SECTION_OF: dict[EntityType, AppendixSection] = {
    "character": "characters",
    "place": "places",
    "organization": "glossary",
    "item": "glossary",
    "term": "glossary",
}


class AppendixSettings(BaseModel):
    """Which appendices the export adds. Off by default: nothing changes for existing books."""

    characters: bool = False
    places: bool = False
    glossary: bool = False
    # Front matter of a series volume from volume 2 on
    previously: bool = False


class StoredAppendix(BaseModel):
    settings: AppendixSettings = Field(default_factory=AppendixSettings)
    # Own text per entry ID (series entries have negative IDs); missing = Bible description
    texts: dict[int, str] = Field(default_factory=dict)
    excluded: list[int] = Field(default_factory=list)
    # Own "Previously" text; empty = built from the earlier volumes' summaries
    previously: str = ""


class AppendixEntry(BaseModel):
    entity_id: int
    name: str
    type: EntityType
    section: AppendixSection
    text: str
    # The text is the author's own (or Claude's), not the Bible description
    own_text: bool
    include: bool


class Appendix(BaseModel):
    settings: AppendixSettings
    # Confirmed Bible entries named in at least one approved chapter, sorted by name
    entries: list[AppendixEntry]
    is_sequel: bool
    previously: str
    previously_default: str


class EntryUpdate(BaseModel):
    entity_id: int
    # None = back to the Bible description
    text: str | None = Field(default=None, max_length=2000)
    include: bool = True


class AppendixUpdate(BaseModel):
    settings: AppendixSettings | None = None
    entries: list[EntryUpdate] | None = None
    previously: str | None = Field(default=None, max_length=20_000)


class _GeneratedEntry(BaseModel):
    entity_id: int
    text: str


class GeneratedAppendix(BaseModel):
    """Claude's answer: one spoiler-free line per entry, and the "Previously" text."""

    entries: list[_GeneratedEntry]
    previously: str = ""
