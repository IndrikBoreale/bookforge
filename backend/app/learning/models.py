from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.projects.models import Genre

RuleStatus = Literal["proposed", "active", "rejected"]
RuleGenre = Genre


class RuleExample(BaseModel):
    before: str
    after: str


class LearnedRule(BaseModel):
    id: int
    language: Literal["de", "en"]
    genre: RuleGenre | None = None  # None = applies to all genres
    text: str
    status: RuleStatus
    evidence_count: int
    examples: list[RuleExample]
    sources: list[str]
    created_at: datetime
    updated_at: datetime


class RuleCreate(BaseModel):
    language: Literal["de", "en"] = "de"
    genre: RuleGenre | None = None
    text: str = Field(min_length=3, max_length=500)
    status: RuleStatus = "active"


class RuleUpdate(BaseModel):
    text: str | None = Field(default=None, min_length=3, max_length=500)
    status: RuleStatus | None = None
    genre: RuleGenre | Literal["general"] | None = Field(
        default=None, description="'general' macht die Regel genreübergreifend."
    )


class LearningRun(BaseModel):
    id: int
    project: str
    chapter: int
    status: Literal["done", "skipped", "failed"]
    changes: int
    new_rules: int
    updated_rules: int
    error: str | None
    created_at: datetime
