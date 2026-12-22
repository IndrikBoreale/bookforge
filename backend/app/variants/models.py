from datetime import datetime

from pydantic import BaseModel, Field


class VariantCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    # First chapter of the new turn; every chapter before it is shared with the original
    branch_from: int = Field(ge=1)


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


class VariantOverview(BaseModel):
    """The versions of one book, the same whether asked for the original or a variant."""

    original: str
    # None: the original is not on this device (a restored variant)
    original_title: str | None
    # The latest chapter a new variant may start at
    last_branch: int
    variants: list[VariantInfo]


class SharedPart(BaseModel):
    """`variant.json`: the original's chapters before the branch as the variant took them
    over, one fingerprint per chapter."""

    fingerprints: dict[int, str] = Field(default_factory=dict)
