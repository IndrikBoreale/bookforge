"""What the review page of an imported book shows and sends back (M34)."""

from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.bible.models import EntityType


class ReviewEntry(BaseModel):
    """A proposed entry of the volume's Story Bible."""

    id: int
    type: EntityType
    name: str
    aliases: list[str]
    description: str
    first_chapter: int | None


class ImportReview(BaseModel):
    running: bool = Field(description="The import still runs: nothing can be accepted yet.")
    in_series: bool = Field(description="Accepted entries move to the series Bible.")
    entries: list[ReviewEntry]
    to_move: int = Field(
        description="Confirmed entries that are not in the series yet; accepting moves them too."
    )


class AcceptedEntry(BaseModel):
    """Only what the author changed is set, so a change made elsewhere meanwhile stays."""

    id: int
    name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
        | None
    ) = None
    aliases: list[str] | None = None
    description: str | None = None


class ReviewDecision(BaseModel):
    """A proposal that is in neither list was not on the page and stays as it is."""

    accept: list[AcceptedEntry] = Field(default_factory=list)
    reject: list[int] = Field(default_factory=list)


class SeriesChanges(BaseModel):
    """What accepting did in the series, as names of entries."""

    moved: list[str] = Field(default_factory=list)
    described: list[str] = Field(
        default_factory=list,
        description="Already in the series; described anew from this volume on.",
    )
    unchanged: list[str] = Field(
        default_factory=list, description="Already in the series, with nothing new to say."
    )
    kept: list[str] = Field(
        default_factory=list, description="Confirmed, but they clash and stay in the volume."
    )


class ReviewResult(SeriesChanges):
    accepted: int
    rejected: int
    skipped: list[int] = Field(
        description="Confirmed or removed elsewhere meanwhile: the edit or rejection had no effect."
    )
