from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ThreadStatus = Literal["opened", "developed", "resolved"]
SetupStatus = Literal["planted", "paid_off", "dropped"]

# Order of thread states: a thread only moves forward automatically.
THREAD_ORDER: dict[str, int] = {"opened": 0, "developed": 1, "resolved": 2}


class OutlineEntryFields(BaseModel):
    title: str = Field(default="", max_length=200)
    goal: str = ""
    events: str = ""
    pov: str = Field(default="", max_length=200)
    notes: str = ""
    target_words: int | None = Field(default=None, ge=100, le=50_000)
    pinned: bool = False  # Stays as it is when Claude proposes the outline again


class OutlineEntryInput(OutlineEntryFields):
    # Chapter number this entry had when the outline was loaded (None = new entry). Saving
    # moves thread and setup chapter numbers along with it.
    source: int | None = Field(default=None, ge=1)


class OutlineEntry(OutlineEntryFields):
    """One planned chapter. The chapter number is its position in the outline (1-based)."""

    number: int


class LengthReport(BaseModel):
    """Planned or written words compared with the project's length limits."""

    total: int = 0
    chapters: int = 0
    # Codes like "book_below_min", "chapters_above_max", "chapter_below_min"
    issues: list[str] = Field(default_factory=list)
    # Chapter numbers outside the chapter limits
    short_chapters: list[int] = Field(default_factory=list)
    long_chapters: list[int] = Field(default_factory=list)


class ChapterTarget(BaseModel):
    """Word target of one chapter (outline target or guide value, within the limits)."""

    words: int


class Outline(BaseModel):
    entries: list[OutlineEntry]
    target_chapters: int | None
    generated_at: datetime | None
    updated_at: datetime | None
    length: LengthReport = Field(default_factory=LengthReport)
    # Chapters that stay like pinned ones: approved, or shared with a variant's original
    fixed: list[int] = Field(default_factory=list)


class OutlineSave(BaseModel):
    entries: list[OutlineEntryInput] = Field(max_length=200)
    target_chapters: int | None = Field(default=None, ge=1, le=200)


class OutlineGenerate(BaseModel):
    target_chapters: int | None = Field(default=None, ge=1, le=200)
    instructions: str = ""


class PlanDerive(BaseModel):
    """Derive plot threads and setups from the script without touching the outline."""

    instructions: str = ""


class DeriveResult(BaseModel):
    new_threads: int = 0
    new_setups: int = 0


class ThreadEvent(BaseModel):
    chapter: int = Field(ge=1)
    kind: ThreadStatus
    note: str = ""
    auto: bool = False  # Suggested by Claude after approval (replaced on re-approval)


class ThreadInput(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    status: ThreadStatus = "opened"
    events: list[ThreadEvent] = Field(default_factory=list)
    # Planned chapters (editable, None = flexible). The events record what the text did.
    planned_open_chapter: int | None = Field(default=None, ge=1)
    planned_resolve_chapter: int | None = Field(default=None, ge=1)
    proposed: bool = False


class ThreadUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: ThreadStatus | None = None
    events: list[ThreadEvent] | None = None
    planned_open_chapter: int | None = Field(default=None, ge=1)
    planned_resolve_chapter: int | None = Field(default=None, ge=1)
    proposed: bool | None = None


class PlotThread(ThreadInput):
    id: int
    tracked: bool = False  # Read from the text of a chapter, not planned (outline/trim.py)
    created_at: datetime
    updated_at: datetime

    @property
    def chapters(self) -> list[int]:
        return sorted({e.chapter for e in self.events})


class SetupInput(BaseModel):
    description: str = Field(min_length=1)
    payoff: str = ""  # Expected payoff
    planted_chapter: int | None = Field(default=None, ge=1)
    payoff_chapter: int | None = Field(default=None, ge=1)  # Planned chapter of the payoff
    status: SetupStatus = "planted"
    resolved_chapter: int | None = Field(default=None, ge=1)  # Where it was actually paid off
    thread_id: int | None = None
    proposed: bool = False


class SetupUpdate(BaseModel):
    description: str | None = Field(default=None, min_length=1)
    payoff: str | None = None
    planted_chapter: int | None = Field(default=None, ge=1)
    payoff_chapter: int | None = Field(default=None, ge=1)
    status: SetupStatus | None = None
    resolved_chapter: int | None = Field(default=None, ge=1)
    thread_id: int | None = None
    proposed: bool | None = None


class Setup(SetupInput):
    id: int
    created_at: datetime
    updated_at: datetime


class TrackResult(BaseModel):
    """What the tracking after approving a chapter changed."""

    chapter: int
    new_threads: int = 0
    updated_threads: int = 0
    new_setups: int = 0
    paid_off: int = 0


class PlanStatus(BaseModel):
    """Open threads and setups, for the whole-book review and the export check."""

    open_threads: list[PlotThread]
    open_setups: list[Setup]
    overdue_setups: list[Setup]
    missing_chapters: list[int]  # Outline entries without a written chapter
