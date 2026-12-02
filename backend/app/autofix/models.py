"""Located edit proposals for findings of the whole-book review (M20)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.chapters.models import DiffSegment

# ready: proposal waits for the author; needs_author: Claude asks the author a question
# (the edits may still be accepted); stale: a chapter changed so the passage is gone
FixStatus = Literal["ready", "needs_author", "accepted", "rejected", "stale"]
EditOp = Literal["replace", "insert_after"]


class Passage(BaseModel):
    """A located paragraph: chapter_text[start:end] == text in the base version."""

    id: str
    chapter: int
    start: int
    end: int
    text: str


class FixEdit(BaseModel):
    passage_id: str
    op: EditOp
    replacement: str
    rationale: str = ""


class EditPreview(BaseModel):
    """Local prose diff of one edit (the passage before and after)."""

    passage_id: str
    chapter: int
    op: EditOp
    segments: list[DiffSegment]


class IssueFix(BaseModel):
    id: int
    issue_id: int
    status: FixStatus
    instruction: str
    question: str
    passages: list[Passage]
    edits: list[FixEdit]
    bases: dict[int, int]  # chapter -> version the passages were located in
    previews: list[EditPreview] = Field(default_factory=list)
    created_at: datetime
    resolved_at: datetime | None


class ProposeRequest(BaseModel):
    instruction: str = Field(default="", max_length=2000)


class AcceptRequest(BaseModel):
    """Replacement texts the author edited before accepting, by passage id."""

    replacements: dict[str, str] = Field(default_factory=dict)
