from datetime import datetime
from typing import Literal, get_args

from pydantic import BaseModel, Field

from app.chapters.models import ChapterStatus
from app.outline.models import OutlineEntryFields


class VariantCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    # First chapter of the new turn; every chapter before it is shared with the original
    branch_from: int = Field(ge=1)


class SharedChange(BaseModel):
    """A chapter before the branch the original changed since the variant took it over."""

    number: int
    # Only an approved chapter can be taken over: the variant cannot approve it itself
    state: Literal["ready", "open", "deleted"]


class VariantInfo(BaseModel):
    slug: str
    title: str
    branch_from: int
    branched_at: datetime
    # Chapters from `branch_from` on: planned or written, approved, and their words
    chapters: int
    approved: int
    words: int
    cost_usd: float
    # Empty as well if the original is not on this device
    changed: list[SharedChange]


class VariantOverview(BaseModel):
    """The versions of one book, the same whether asked for the original or a variant."""

    original: str
    # None: the original is not on this device (a restored variant)
    original_title: str | None
    # The latest chapter a new variant may start at
    last_branch: int
    variants: list[VariantInfo]


PlanField = Literal[
    "title", "chapter_title", "pov", "goal", "events", "notes", "target_words", "brief"
]
PLAN_FIELDS: tuple[PlanField, ...] = get_args(PlanField)


class VersionChapter(OutlineEntryFields):
    """One chapter of one version: its outline entry, then the chapter itself."""

    chapter_title: str = ""
    brief: str = ""
    # None: only planned in the outline, the chapter does not exist yet
    status: ChapterStatus | None = None
    words: int = 0


class ComparedChapter(BaseModel):
    number: int
    # None: this version has no such chapter
    original: VersionChapter | None
    variant: VersionChapter | None
    # The parts of the plan that differ; empty if only one version has the chapter
    changed: list[PlanField]


class VariantComparison(BaseModel):
    """A variant next to its original from the branch on; the texts are loaded separately."""

    original: str
    original_title: str
    variant: str
    variant_title: str
    branch_from: int
    chapters: list[ComparedChapter]


class SharedPart(BaseModel):
    """`variant.json`: the original's chapters before the branch as the variant took them
    over, one fingerprint per chapter."""

    fingerprints: dict[int, str] = Field(default_factory=dict)


class DiscardedVariant(BaseModel):
    title: str
    original: str
    # Full path of the backup taken before
    backup: str
