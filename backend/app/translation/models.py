from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.bible.models import EntityType


class GlossaryEntry(BaseModel):
    source_id: int
    type: EntityType
    source_name: str
    source_aliases: list[str]
    name: str
    aliases: list[str]
    description: str
    keep: bool
    reason: str
    status: Literal["proposed", "confirmed"]
    target_entity_id: int | None = None


class GlossaryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    aliases: list[str] | None = None
    description: str | None = None
    keep: bool | None = None
    status: Literal["proposed", "confirmed"] | None = None


ChapterState = Literal["pending", "done", "failed"]


class TranslationJob(BaseModel):
    id: int
    batch_id: str
    # "failed": the API does not show the batch, or has no results of it any more
    status: Literal["in_progress", "ended", "failed"]
    chapters: dict[str, ChapterState]
    errors: dict[str, str]
    counts: dict[str, int]
    created_at: datetime
    finished_at: datetime | None
    resumed_at: datetime | None = Field(
        default=None, description="A job that had failed went on then, instead of a new batch."
    )


class TranslationOverview(BaseModel):
    source: str
    source_title: str
    glossary: list[GlossaryEntry]
    job: TranslationJob | None
    source_chapters: list[int]
    to_translate: list[int] = Field(
        description="Of these, the ones a batch translates: not approved in the translation yet."
    )
    untranslated_rules: list[str] = Field(
        description="The author's own genre rules that still read as in the original."
    )
    untranslated_naming_rules: list[str]


class RetranslateRequest(BaseModel):
    feedback: str = ""
