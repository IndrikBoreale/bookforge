"""Suggested book info and project description, collected after an import or script upload."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

PrefillField = Literal[
    "author",
    "subtitle",
    "copyright_year",
    "imprint",
    "acknowledgements",
    "about_author",
    "description",
]
# Order of the suggestions on the card; all but "description" belong to project.book.
FIELDS: tuple[PrefillField, ...] = (
    "author",
    "subtitle",
    "copyright_year",
    "imprint",
    "acknowledgements",
    "about_author",
    "description",
)


class PrefillSource(BaseModel):
    """What a suggestion run reads: matter found by heading, file metadata and text."""

    head: str = Field(default="", description="Title page, imprint and the story's start.")
    tail: str = Field(default="", description="End of the book, for back matter.")
    summaries: str = ""
    matter: dict[str, str] = Field(default_factory=dict)
    meta_author: str = ""


class PrefillSuggestions(BaseModel):
    source: Literal["import", "script"]
    created_at: datetime
    fields: dict[PrefillField, str | int] = Field(default_factory=dict)


class PrefillAccept(BaseModel):
    fields: list[PrefillField] = Field(min_length=1)
