from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# pending: changes wait for the author; applied/discarded: decided; stale: the chapter text
# no longer matches the exported file, so its changes cannot be placed
ChapterImportStatus = Literal["pending", "applied", "discarded", "stale"]


class EditorChange(BaseModel):
    """Paragraphs `start`..`end` (exclusive) of the chapter replaced by `new` (Markdown)."""

    id: int
    start: int
    end: int
    old: list[str]
    new: list[str]


class ChapterImport(BaseModel):
    chapter: int
    title: str
    status: ChapterImportStatus
    # Content hash of the chapter text the changes were placed on
    base_hash: str = ""
    changes: list[EditorChange] = Field(default_factory=list)
    comments: int = 0


class EditorImport(BaseModel):
    filename: str
    imported_at: datetime
    chapters: list[ChapterImport]
    # The file has no tracked changes at all (e.g. saved without "Track changes")
    tracked: bool
    comments: int


class ApplyRequest(BaseModel):
    # IDs of the changes to accept; the others are rejected
    accept: list[int] = Field(default_factory=list)
