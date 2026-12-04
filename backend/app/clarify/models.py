from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.bible.models import EntityType

# Where an answer goes: the chapter's clarifications (part of its context) or also the Bible
Target = Literal["note", "bible"]

MAX_QUESTIONS = 4


class Question(BaseModel):
    id: int
    chapter: int
    question: str
    options: list[str]
    # The Bible entry the question is about, if Claude named one
    entity_name: str | None = None
    entity_type: EntityType | None = None
    answer: str | None = None
    target: Target = "note"
    entity_id: int | None = None
    created_at: datetime
    answered_at: datetime | None = None


class AnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)
    target: Target = "note"
    # Overrides the entry Claude named (bible target only)
    entity_name: str | None = Field(default=None, max_length=120)

    @field_validator("answer")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("empty")
        return v


class ProposedQuestion(BaseModel):
    """One question as Claude returns it (validated before it is stored)."""

    question: str = Field(min_length=5, max_length=400)
    options: list[str] = Field(min_length=2, max_length=4)
    entity_name: str | None = None
    entity_type: EntityType | None = None

    @field_validator("options")
    @classmethod
    def _clean(cls, v: list[str]) -> list[str]:
        seen: list[str] = []
        for option in (" ".join(o.split())[:200] for o in v):
            if option and option.casefold() not in {s.casefold() for s in seen}:
                seen.append(option)
        if len(seen) < 2:
            raise ValueError("too few options")
        return seen
