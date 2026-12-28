from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.bible.models import Entity

# Workflow of a chapter:
# planned: plan (title, notes, scene plan) prepared, still editable
# plan_approved: plan fixed by the author, the chapter may be written
# review_pending: text written or changed, the checks are still due
# auto_checked: the automatic check ran on the current text
# approved: the author's own (human) review is done, the chapter is accepted
ChapterStatus = Literal["planned", "plan_approved", "review_pending", "auto_checked", "approved"]
# Requests that lock the chapter in every page that shows it, not only in the one that sent them
RunningRequest = Literal["approve", "beats", "draft"]
# Steps while Claude writes a chapter text (M25)
DraftPhase = Literal["context", "writing", "saving", "extracting"]
IssueStatus = Literal["open", "fixed", "dismissed"]
# passage: Claude rewrote one selected passage (M16), the rest is unchanged
# autopilot: the autopilot (M19) rewrote passages; its notes are not the author's feedback
# fix: an accepted located fix of a whole-book review finding (M20), written by Claude
# imported: text of a finished book imported as a series volume
# replace: a book-wide search and replace or a Story Bible rename changed words mechanically
# editor: changes of a human editor accepted from a Word file with tracked changes
VersionKind = Literal[
    "generated",
    "regenerated",
    "edited",
    "translated",
    "passage",
    "autopilot",
    "fix",
    "imported",
    "replace",
    "editor",
]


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
    open_issues: int = 0  # Open logic problems from the whole-book check


class ChapterQuote(BaseModel):
    """A verbatim passage of one chapter involved in a finding (M20)."""

    chapter: int
    quote: str


class LogicIssue(BaseModel):
    """A contradiction or error found by a later whole-book check."""

    id: int
    chapters: list[int]
    category: str
    severity: str
    quote: str
    quotes: list[ChapterQuote] = Field(default_factory=list)
    source: str = "review"
    fingerprint: str = ""
    explanation: str
    suggestion: str
    # M26: ways to resolve the finding, chosen on a decision card
    options: list[str] = Field(default_factory=list)
    status: IssueStatus
    fixed_chapter: int | None
    created_at: datetime
    resolved_at: datetime | None


class PlanningStatus(BaseModel):
    """Whether chapters may be planned ahead and which outline entries have no chapter yet."""

    script: str  # Status of the script review: ready, no_script, not_analyzed, ...
    outline_entries: int
    bible_entries: int  # Confirmed Story Bible entries
    timeline_entries: int  # Script analysis, confirmed events and chapter time anchors
    missing: list[str]  # Unmet prerequisites: script, outline, bible, timeline
    ready: bool
    unplanned: list[int]  # Outline entries after the last chapter


class VersionInfo(BaseModel):
    version: int
    kind: VersionKind
    feedback: str
    word_count: int
    created_at: datetime


class Version(VersionInfo):
    content: str


class Unfinished(BaseModel):
    """Claude's last attempt to write the chapter ended without the author's doing (#439)."""

    status: Literal["failed", "interrupted"]  # interrupted: the app was restarted
    stored: bool = False  # The new text is there, only the search for new names may be missing
    error: dict | None = None  # code and params of a failure


class ChapterDetail(Chapter):
    content: str
    running: RunningRequest | None  # The request at work on the chapter right now
    unfinished: Unfinished | None = None  # Shown until the author has seen it
    versions: list[VersionInfo]
    proposed_entities: list[Entity]
    issues: list[LogicIssue] = Field(default_factory=list)  # Open logic problems
    # Fixed by a located fix (M20) while the fixed chapter is not approved again yet
    fixed_issues: list[LogicIssue] = Field(default_factory=list)


class ContentUpdate(BaseModel):
    content: str = Field(min_length=1)


ContextPart = Literal["summaries", "previous_end", "outline", "timeline", "examples"]


class FixRequest(BaseModel):
    # M26: the resolution the author chose on the decision card (one of the issue's options
    # or an own text); empty fixes with the explanation and suggestion only
    choice: str = Field(default="", max_length=1000)


class DraftRequest(BaseModel):
    feedback: str = ""
    # M25: per-chapter context parts left out of this draft
    exclude: list[ContextPart] = []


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
    # M26: number of variants written in parallel (streaming only; accept takes one)
    variants: int = Field(default=1, ge=1, le=3)


class PassageAccept(PassageRequest):
    replacement: str = Field(min_length=1)
