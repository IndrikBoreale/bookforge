from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.content_notes.models import Category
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


class CoverBrief(BaseModel):
    """Briefing for a cover designer or an image AI (feature 10)."""

    mood: str = ""
    motifs: list[str] = Field(default_factory=list)
    palette: list[str] = Field(default_factory=list)
    typography: str = ""
    composition: str = ""
    # What covers of the genre usually show, so readers recognise it
    conventions: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)
    # One English prompt for an image AI, without any lettering
    image_prompt: str = ""


class APlusModule(BaseModel):
    """One image-and-text module of Amazon A+ content."""

    headline: str = ""
    text: str = ""
    image_idea: str = ""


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
    cover_brief: CoverBrief | None = None
    aplus: list[APlusModule] = Field(default_factory=list, max_length=7)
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
    cover_brief: CoverBrief | None = None
    aplus: list[APlusModule] | None = Field(default=None, max_length=7)


CreativePart = Literal["cover_brief", "aplus"]


class CreativeRequest(BaseModel):
    feedback: str = Field(default="", max_length=4000)


class GenerateRequest(BaseModel):
    fields: list[MarketingField] = Field(default_factory=lambda: list(FIELDS), min_length=1)
    feedback: str = Field(default="", max_length=4000)


class ContentLevel(BaseModel):
    category: Category
    level: int


class ContentRating(BaseModel):
    """The stored content notes, as far as the KDP listing needs them (local, no Claude)."""

    min_age: int
    # Youngest target reader of a children's or YA book, else None
    target_age: int | None
    # Categories rated 2 or more, strongest first
    categories: list[ContentLevel]
    # Sexual content is explicit (level 3): KDP asks for this in the listing
    adult: bool
    # Chapters with text whose rating is missing or stale
    unrated: int


class MarketingOverview(BaseModel):
    texts: MarketingTexts
    issues: dict[str, list[Issue]]
    language: str
    marketplace: str
    limits: dict[str, int]
    blurb_length: int
    has_summaries: bool
    has_text: bool
    # None before any chapter is rated
    content_rating: ContentRating | None
