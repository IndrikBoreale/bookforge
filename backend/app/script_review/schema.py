"""JSON schema of the script analysis answer (enforced by the API)."""

from typing import Literal

from pydantic import BaseModel

from app.llm.schema import strict_schema


class _Attribute(BaseModel):
    key: str
    value: str


class _Entity(BaseModel):
    type: Literal["character", "place", "organization", "item", "term"]
    name: str
    aliases: list[str]
    description: str
    attributes: list[_Attribute]


class _Passage(BaseModel):
    file: str
    quote: str


class _Contradiction(BaseModel):
    topic: str
    explanation: str
    passages: list[_Passage]
    options: list[str]


class _Analysis(BaseModel):
    summary: str
    entities: list[_Entity]
    plot_points: list[str]
    timeline: list[str]
    world_rules: list[str]
    open_questions: list[str]
    contradictions: list[_Contradiction]


ANALYSIS_SCHEMA = strict_schema(_Analysis)
