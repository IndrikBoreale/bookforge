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


class NewProblem(BaseModel):
    """A new contradiction the accepted fix introduced, found by the verification."""

    chapter: int
    quote: str
    explanation: str


class FixVerification(BaseModel):
    """Haiku check after accepting (M20): is the finding resolved, did the edit add problems?
    New problems are stored as open issues (source "verify"), see `new_issues`. `skipped`:
    the check did not run on accept ("budget": the budget was used up; "error": it failed),
    `resolved` is then None and the author can run it again."""

    resolved: bool | None = None
    skipped: Literal["budget", "error"] | None = None
    note: str = ""
    new_problems: list[NewProblem] = Field(default_factory=list)
    new_issues: list[int] = Field(default_factory=list)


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
    # Set after accepting; None: not checked yet
    verification: FixVerification | None = None
    created_at: datetime
    resolved_at: datetime | None


class ProposeRequest(BaseModel):
    instruction: str = Field(default="", max_length=2000)


class AcceptRequest(BaseModel):
    """Replacement texts the author edited before accepting, by passage id."""

    replacements: dict[str, str] = Field(default_factory=dict)


# pending: waits in the batch; done: proposal stored; failed: see errors; skipped: the
# finding was resolved or proposed otherwise while the batch ran
JobState = Literal["pending", "done", "failed", "skipped"]


class FixJob(BaseModel):
    """A "Propose all" run on the Batch API. states and errors by issue id."""

    id: int
    batch_id: str
    # "failed": the API does not show the batch, or has no results of it any more
    status: Literal["in_progress", "ended", "failed"]
    states: dict[int, JobState]
    errors: dict[int, str]
    counts: dict[str, int]
    created_at: datetime
    finished_at: datetime | None


class QueueItem(BaseModel):
    issue_id: int
    # review, thread, setup, state (M20 slice 4) or repetition (#167)
    source: str
    chapters: list[int]
    category: str
    severity: str
    explanation: str
    # Latest proposal; None: none yet
    fix_status: FixStatus | None
    # Waits in a running batch
    queued: bool


class FixQueue(BaseModel):
    """Open findings of the whole-book review with their proposal status."""

    items: list[QueueItem]
    # Findings that "Propose all" would propose (no proposal yet, or an outdated one)
    candidates: list[int]
    batch_from: int
    job: FixJob | None


class ProposeAllResult(BaseModel):
    """immediate: proposed now (proposed/failed); batch: submitted as `job`."""

    mode: Literal["immediate", "batch"]
    proposed: list[int]
    failed: dict[int, str]
    job: FixJob | None
