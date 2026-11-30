from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.bible.models import Entity

ChapterStatus = Literal["planned", "draft", "approved"]
VersionKind = Literal["generated", "regenerated", "edited", "translated"]


class ChapterCreate(BaseModel):
    title: str = Field(default="", max_length=200)
    brief: str = ""


class ChapterUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    brief: str | None = None
    beats: str | None = None


class Chapter(BaseModel):
    number: int
    title: str
    brief: str
    beats: str
    status: ChapterStatus
    summary: str
    word_count: int
    version_count: int
    created_at: datetime
    updated_at: datetime
    approved_at: datetime | None


class VersionInfo(BaseModel):
    version: int
    kind: VersionKind
    feedback: str
    word_count: int
    created_at: datetime


class Version(VersionInfo):
    content: str


class ChapterDetail(Chapter):
    content: str
    versions: list[VersionInfo]
    proposed_entities: list[Entity]


class ContentUpdate(BaseModel):
    content: str = Field(min_length=1)


class DraftRequest(BaseModel):
    feedback: str = ""
