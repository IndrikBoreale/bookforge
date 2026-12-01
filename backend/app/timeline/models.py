from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.bible.models import EntityType
from app.chapters.models import ChapterStatus

StateStatus = Literal["proposed", "confirmed"]

# Fields of a state snapshot. An empty value means "unchanged since the previous chapter".
STATE_FIELDS = ("location", "condition", "knowledge", "possessions", "relationships", "special")


class TimelineUpdate(BaseModel):
    time_anchor: str | None = Field(default=None, max_length=300)
    duration: str | None = Field(default=None, max_length=300)
    events: list[str] | None = None
    status: StateStatus | None = None

    @field_validator("events")
    @classmethod
    def _clean_events(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return [e.strip() for e in v if e.strip()]


class TimelineEntry(BaseModel):
    chapter: int
    time_anchor: str = ""
    duration: str = ""
    events: list[str] = Field(default_factory=list)
    status: StateStatus = "confirmed"
    updated_at: datetime


class StateFields(BaseModel):
    location: str = ""
    condition: str = ""
    knowledge: str = ""
    possessions: str = ""
    relationships: str = ""
    special: str = ""  # Magic, technology, powers, implants … (genre-specific)


class StateUpdate(BaseModel):
    location: str | None = None
    condition: str | None = None
    knowledge: str | None = None
    possessions: str | None = None
    relationships: str | None = None
    special: str | None = None
    status: StateStatus | None = None


class StateCreate(StateFields):
    entity_id: int
    status: StateStatus = "confirmed"


class EntityState(StateFields):
    """Changes of one Bible entity during one chapter (state at the chapter's end)."""

    id: int
    chapter: int
    entity_id: int
    status: StateStatus
    updated_at: datetime


class EntityRef(BaseModel):
    id: int
    type: EntityType
    name: str


class ChapterTimeline(BaseModel):
    number: int
    title: str
    chapter_status: ChapterStatus
    timeline: TimelineEntry | None
    states: list[EntityState]


class TimelineOverview(BaseModel):
    chapters: list[ChapterTimeline]
    entities: list[EntityRef]


class MergedState(StateFields):
    """Current state of an entity as of a chapter: per field the latest non-empty value."""

    entity_id: int
    name: str
    type: EntityType
    # Chapter in which each field was last changed
    since: dict[str, int] = Field(default_factory=dict)


class StateAsOf(BaseModel):
    chapter: int
    time_anchor: str
    states: list[MergedState]


ConflictCategory = Literal[
    "knowledge", "location", "travel", "injury", "possession", "time", "other"
]


class StateConflict(BaseModel):
    category: ConflictCategory
    severity: Literal["high", "medium", "low"]
    entity: str
    quote: str
    explanation: str
    suggestion: str


class StateCheckReport(BaseModel):
    chapter: int
    as_of: int  # The state from the end of this chapter was used (0 = start of book)
    created_at: datetime
    conflicts: list[StateConflict]


# --- Story timeline from the script -------------------------------------------------


class ScriptEventInput(BaseModel):
    id: str | None = None
    time_anchor: str = Field(default="", max_length=300)
    event: str = Field(min_length=1, max_length=2000)
    chapter: int | None = Field(default=None, ge=1)
    status: StateStatus = "confirmed"

    @field_validator("time_anchor", "event")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class ScriptEvent(ScriptEventInput):
    id: str


class ScriptTimelineSave(BaseModel):
    events: list[ScriptEventInput] = Field(max_length=500)


class StoredScriptTimeline(BaseModel):
    events: list[ScriptEvent] = Field(default_factory=list)
    # None until Claude generated the timeline once.
    sufficient: bool | None = None
    note: str = ""
    fingerprint: str = ""
    generated_at: datetime | None = None
    applied_chapters: list[int] = Field(default_factory=list)


class ScriptTimeline(StoredScriptTimeline):
    stale: bool = Field(default=False, description="Script changed since the generation.")
