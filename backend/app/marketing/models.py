from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.marketing.rules import Issue

MarketingField = Literal["blurb", "tagline", "keywords", "categories", "author_bio", "excerpt"]
FIELDS: tuple[MarketingField, ...] = (
    "blurb",
    "tagline",
    "keywords",
    "categories",
    "author_bio",
    "excerpt",
)
BlurbPlacement = Literal["none", "front", "back"]


class CategorySuggestion(BaseModel):
    path: str = Field(max_length=300)
    reason: str = Field(default="", max_length=1000)


class MarketingTexts(BaseModel):
    """Listing texts for KDP, stored per project."""

    blurb: str = Field(default="", description="Book description as KDP HTML.")
    tagline: str = ""
    keywords: list[str] = Field(default_factory=list, max_length=20)
    categories: list[CategorySuggestion] = Field(default_factory=list, max_length=10)
    author_bio: str = ""
    excerpt: str = ""
    excerpt_chapter: int | None = None
    blurb_in_export: BlurbPlacement = "none"
    generated_at: dict[str, datetime] = Field(default_factory=dict)
    updated_at: datetime | None = None


class MarketingUpdate(BaseModel):
    blurb: str | None = None
    tagline: str | None = None
    keywords: list[str] | None = Field(default=None, max_length=20)
    categories: list[CategorySuggestion] | None = Field(default=None, max_length=10)
    author_bio: str | None = None
    excerpt: str | None = None
    blurb_in_export: BlurbPlacement | None = None


class GenerateRequest(BaseModel):
    fields: list[MarketingField] = Field(default_factory=lambda: list(FIELDS), min_length=1)
    feedback: str = Field(default="", max_length=4000)


class MarketingOverview(BaseModel):
    texts: MarketingTexts
    issues: dict[str, list[Issue]]
    language: str
    marketplace: str
    limits: dict[str, int]
    blurb_length: int
    has_summaries: bool
    has_text: bool
