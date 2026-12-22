from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

# "ended": from this chapter on the two have no relationship any more
RelationKind = Literal[
    "family", "love", "friendship", "alliance", "work", "rivalry", "enmity", "other", "ended"
]


class RelationInput(BaseModel):
    """How two characters stand to each other from `chapter` on, until a later entry of the
    same pair takes over. IDs are negative for entries of the series Bible."""

    a_id: int
    b_id: int
    kind: RelationKind
    label: str = Field(default="", max_length=200)
    chapter: int = Field(default=1, ge=1)
    proposed: bool = False


class RelationUpdate(BaseModel):
    a_id: int | None = None
    b_id: int | None = None
    kind: RelationKind | None = None
    label: str | None = Field(default=None, max_length=200)
    chapter: int | None = Field(default=None, ge=1)
    proposed: bool | None = None


class Relation(RelationInput):
    id: int
    created_at: datetime
    updated_at: datetime


class RelationChapter(BaseModel):
    number: int
    title: str


class RelationCharacter(BaseModel):
    id: int
    name: str


class Place(BaseModel):
    id: int
    name: str
    description: str
    # Mentions per chapter number (only chapters with at least one)
    mentions: dict[int, int]


class RelationOverview(BaseModel):
    chapters: list[RelationChapter]
    characters: list[RelationCharacter]
    relations: list[Relation]
    places: list[Place]


class ProposedRelation(BaseModel):
    a: str
    b: str
    kind: RelationKind
    label: str


class ProposedRelations(BaseModel):
    """Claude's answer for one chapter."""

    relations: list[ProposedRelation]


class BookRelation(ProposedRelation):
    chapter: int


class BookRelations(BaseModel):
    """Claude's answer for the whole book."""

    relations: list[BookRelation]
