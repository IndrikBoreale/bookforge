from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.projects.models import Genre
from app.style.metrics import TextMetrics

LibraryKind = Literal["own", "reference"]
IndexStatus = Literal["pending", "ready", "failed", "unavailable"]
LibraryGenre = Genre

DEFAULT_WEIGHT: dict[str, float] = {"own": 3.0, "reference": 1.0}


class LibraryItem(BaseModel):
    id: int
    title: str
    author: str
    kind: LibraryKind
    language: Literal["de", "en"]
    genre: LibraryGenre | None = None  # None = for both genres
    weight: float
    filename: str
    word_count: int
    index_status: IndexStatus
    created_at: datetime
    source_project: str | None = None


class LibraryItemDetail(LibraryItem):
    metrics: TextMetrics | None
    excerpt: str


class LibraryItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    author: str | None = None
    kind: LibraryKind | None = None
    language: Literal["de", "en"] | None = None
    genre: LibraryGenre | Literal["both"] | None = Field(
        default=None, description="'both' = für beide Genres."
    )
    weight: float | None = Field(default=None, ge=0, le=10)
