from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

EntityType = Literal["character", "place", "organization", "item", "term"]
EntityStatus = Literal["proposed", "confirmed"]


class Voice(BaseModel):
    """How a character speaks: goes into the chapter prompts and is what the dialogue check
    (app/voices) compares lines with."""

    # Word choice, sentence length, tone and register
    style: str = Field(default="", max_length=2000)
    address: str = Field(default="", max_length=500)
    habits: list[str] = Field(default_factory=list, max_length=20)
    avoid: list[str] = Field(default_factory=list, max_length=20)
    examples: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("habits", "avoid", "examples")
    @classmethod
    def _drop_empty(cls, v: list[str]) -> list[str]:
        return [item.strip() for item in v if item.strip()]

    @property
    def empty(self) -> bool:
        texts = (self.style.strip(), self.address.strip())
        return not (any(texts) or self.habits or self.avoid or self.examples)


class EntityBase(BaseModel):
    type: EntityType
    name: str = Field(min_length=1, max_length=120)
    aliases: list[str] = Field(default_factory=list)
    description: str = ""
    attributes: dict[str, str] = Field(default_factory=dict)
    first_chapter: int | None = Field(default=None, ge=1)
    voice: Voice = Field(default_factory=Voice)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v:
            raise ValueError("empty")
        return v

    @field_validator("aliases")
    @classmethod
    def _clean_aliases(cls, v: list[str]) -> list[str]:
        seen: list[str] = []
        for alias in (" ".join(a.split()) for a in v):
            if alias and alias.casefold() not in {s.casefold() for s in seen}:
                seen.append(alias)
        return seen


class EntityCreate(EntityBase):
    status: EntityStatus = "confirmed"
    # Sent with every chapter prompt, even when the chapter's plan does not name it
    always_include: bool = False


class EntityUpdate(BaseModel):
    type: EntityType | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    aliases: list[str] | None = None
    description: str | None = None
    attributes: dict[str, str] | None = None
    first_chapter: int | None = Field(default=None, ge=1)
    status: EntityStatus | None = None
    always_include: bool | None = None
    voice: Voice | None = None


class Entity(EntityBase):
    id: int
    status: EntityStatus
    always_include: bool = False
    created_at: datetime
    updated_at: datetime
