from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.bible.models import Entity

ChapterStatus = Literal["planned", "draft", "approved"]
# passage: Claude rewrote one selected passage (M16), the rest is unchanged
# autopilot: the autopilot (M19) rewrote passages; its notes are not the author's feedback
VersionKind = Literal["generated", "regenerated", "edited", "translated", "passage", "autopilot"]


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


# --- M16: version diff and passage rewrite ---------------------------------------------

DiffOp = Literal["equal", "insert", "delete"]


class DiffSegment(BaseModel):
    op: DiffOp
    text: str


class DiffRequest(BaseModel):
    """Each side is a stored version or a free text (e.g. the unsaved editor text).
    Defaults: from = latest Claude version that differs from the target, to = current text."""

    from_version: int | None = None
    to_version: int | None = None
    from_text: str | None = None
    to_text: str | None = None


class DiffResult(BaseModel):
    from_version: int | None
    to_version: int | None
    segments: list[DiffSegment]
    added_words: int
    removed_words: int


class PassageRequest(BaseModel):
    """The passage is content[start:end]; content is the text the author sees in the editor."""

    content: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    instruction: str = Field(default="", max_length=2000)


class PassageAccept(PassageRequest):
    replacement: str = Field(min_length=1)
