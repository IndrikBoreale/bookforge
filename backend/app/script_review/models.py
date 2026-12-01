from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.bible.models import EntityType

ContradictionStatus = Literal["open", "resolved", "dismissed"]
ReviewStatus = Literal["no_script", "not_analyzed", "stale", "needs_resolution", "ready"]


class ScriptPassage(BaseModel):
    file: str = ""
    quote: str = ""


class Contradiction(BaseModel):
    id: str
    topic: str
    explanation: str = ""
    passages: list[ScriptPassage] = Field(default_factory=list)
    options: list[str] = Field(default_factory=list)
    status: ContradictionStatus = "open"
    resolution: str = ""
    resolved_at: datetime | None = None


class ExtractedEntity(BaseModel):
    type: EntityType
    name: str
    aliases: list[str] = Field(default_factory=list)
    description: str = ""
    attributes: dict[str, str] = Field(default_factory=dict)
    in_bible: bool = Field(default=False, description="Computed on read, not stored.")


class ScriptExtraction(BaseModel):
    summary: str = ""
    entities: list[ExtractedEntity] = Field(default_factory=list)
    plot_points: list[str] = Field(default_factory=list)
    timeline: list[str] = Field(default_factory=list)
    world_rules: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    """A resolved contradiction. Survives re-analysis and is passed to the writer."""

    id: str
    topic: str
    resolution: str
    created_at: datetime


class ScriptAnalysis(BaseModel):
    fingerprint: str
    files: list[str]
    analyzed_at: datetime
    extraction: ScriptExtraction
    contradictions: list[Contradiction] = Field(default_factory=list)


class StoredReview(BaseModel):
    analysis: ScriptAnalysis | None = None
    decisions: list[Decision] = Field(default_factory=list)


class ScriptReview(BaseModel):
    status: ReviewStatus
    open_count: int = 0
    analysis: ScriptAnalysis | None = None
    decisions: list[Decision] = Field(default_factory=list)


class ResolveRequest(BaseModel):
    resolution: str = Field(min_length=1, max_length=4000)


class AdoptRequest(BaseModel):
    names: list[str] = Field(min_length=1)


class AdoptResult(BaseModel):
    created: list[str]
    skipped: list[str]
