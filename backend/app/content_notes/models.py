from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "violence",
    "sexual",
    "language",
    "substances",
    "self_harm",
    "abuse",
    "death",
    "horror",
    "discrimination",
]
CATEGORIES: tuple[Category, ...] = (
    "violence",
    "sexual",
    "language",
    "substances",
    "self_harm",
    "abuse",
    "death",
    "horror",
    "discrimination",
)
# 0 none, 1 mild (mentioned, off-page), 2 moderate (shown), 3 strong (explicit, detailed)
Level = int


class ChapterRating(BaseModel):
    chapter: int
    content_hash: str
    levels: dict[Category, int] = Field(default_factory=dict)
    # Short, spoiler-free phrases, e.g. "Kampf mit Schwerverletzten"
    notes: list[str] = Field(default_factory=list)
    rated_at: datetime


class StoredNotes(BaseModel):
    ratings: dict[int, ChapterRating] = Field(default_factory=dict)
    # Page "Content notes" before chapter 1 in the export
    export: bool = False
    # Own text of that page; empty = built from the ratings
    text: str = ""


class ChapterNotes(BaseModel):
    chapter: int
    title: str
    rating: ChapterRating | None
    # The chapter text changed after its rating
    stale: bool


class ContentNotes(BaseModel):
    chapters: list[ChapterNotes]
    # Highest level per category over all rated chapters
    book_levels: dict[Category, int]
    # Recommended minimum age (0, 6, 12, 16, 18); None before any rating
    min_age: int | None
    # The categories that raise the age, highest first
    age_reasons: list[Category]
    # Youngest age of the project's target readers (children's and YA subgenres), else None
    target_age: int | None
    export: bool
    text: str
    text_default: str
    # Chapters with text that have no current rating
    todo: list[int]


class ContentNotesUpdate(BaseModel):
    export: bool | None = None
    text: str | None = Field(default=None, max_length=5000)


class _Level(BaseModel):
    category: Category
    level: int


class _Note(BaseModel):
    category: Category
    note: str


class RatingAnswer(BaseModel):
    """Claude's answer for one chapter."""

    levels: list[_Level]
    notes: list[_Note] = Field(default_factory=list)
