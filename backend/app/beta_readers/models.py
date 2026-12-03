from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

Patience = Literal["low", "medium", "high"]
Focus = Literal["plot", "characters", "worldbuilding", "romance", "action"]
FOCUS_VALUES: tuple[Focus, ...] = ("plot", "characters", "worldbuilding", "romance", "action")
PATIENCE_VALUES: tuple[Patience, ...] = ("low", "medium", "high")

MAX_PERSONAS = 5
DEFAULT_SUGGESTIONS = 3
MAX_PEEVES = 10

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)]
Medium = Annotated[str, StringConstraints(strip_whitespace=True, max_length=800)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)]
Peeve = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)]


def _unique[T](values: list[T] | None) -> list[T] | None:
    """Drops duplicates and empty strings, keeping the order."""
    return None if values is None else [v for v in dict.fromkeys(values) if v]


class PersonaFields(BaseModel):
    """A reader from the book's target audience, as the author sees and edits it."""

    name: Name
    portrait: Long = ""
    age_group: Short = ""
    reading_habits: Medium = ""
    genre_expectations: Long = ""
    focus: list[Focus] = Field(default_factory=list, max_length=len(FOCUS_VALUES))
    pet_peeves: list[Peeve] = Field(default_factory=list, max_length=MAX_PEEVES)
    patience: Patience = "medium"

    @field_validator("focus", "pet_peeves")
    @classmethod
    def _dedupe(cls, v: list) -> list:
        return _unique(v)


class PersonaCreate(PersonaFields):
    active: bool = True


class PersonaUpdate(BaseModel):
    name: Name | None = None
    portrait: Long | None = None
    age_group: Short | None = None
    reading_habits: Medium | None = None
    genre_expectations: Long | None = None
    focus: list[Focus] | None = Field(default=None, max_length=len(FOCUS_VALUES))
    pet_peeves: list[Peeve] | None = Field(default=None, max_length=MAX_PEEVES)
    patience: Patience | None = None
    active: bool | None = None

    @field_validator("focus", "pet_peeves")
    @classmethod
    def _dedupe(cls, v: list | None) -> list | None:
        return _unique(v)


class Persona(PersonaCreate):
    id: int
    created_at: datetime
    updated_at: datetime


class SuggestRequest(BaseModel):
    count: int = Field(default=DEFAULT_SUGGESTIONS, ge=1, le=MAX_PERSONAS)
    # True: the suggestions replace all current personas; False: they are added.
    replace: bool = True
