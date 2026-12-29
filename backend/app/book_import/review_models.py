"""What the review page of an imported book shows and sends back (M34)."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.bible.models import EntityType


class ReviewSource(BaseModel):
    """A proposed entry of the volume's Story Bible."""

    id: int
    type: EntityType
    name: str
    aliases: list[str]
    description: str
    first_chapter: int | None


class ReviewEntry(ReviewSource):
    """A proposal, or several that Claude merged under the ID of the first."""

    analysed: bool = Field(default=False, description="Name and description are Claude's.")
    minor: bool = Field(default=False, description="Probably not needed; not selected at first.")
    merged_from: list[ReviewSource] = Field(
        default_factory=list, description="Empty if it is a single proposal."
    )


class ReviewSeriesChange(BaseModel):
    """A new description of an entry of the series, from this volume on."""

    id: int = Field(description="Negative, as for every entry of the series.")
    type: EntityType
    name: str
    before: str
    description: str


class ImportReview(BaseModel):
    read_at: datetime = Field(description="The page shows what was there at this time.")
    running: bool = Field(
        description="The import or the analysis still runs: nothing can be accepted yet."
    )
    in_series: bool = Field(description="Accepted entries move to the series Bible.")
    entries: list[ReviewEntry]
    series_changes: list[ReviewSeriesChange]
    analysed_at: datetime | None = Field(
        description="When Claude merged the entries; None if it did not."
    )
    analysis_error: str | None = Field(description="Error code of the last analysis.")
    can_analyse: bool = Field(description="There is something to analyse, and nothing runs.")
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
    sources: list[int] | None = Field(
        default=None,
        description="The proposals it is made of, as Claude suggests. None: only this one, as it"
        " is in the Story Bible.",
    )


class AcceptedChange(BaseModel):
    id: int
    description: str | None = Field(default=None, description="Only if the author changed it.")


class ReviewDecision(BaseModel):
    """A proposal that is in neither list was not on the page and stays as it is."""

    accept: list[AcceptedEntry] = Field(default_factory=list)
    reject: list[int] = Field(default_factory=list)
    accept_series: list[AcceptedChange] = Field(default_factory=list)
    reject_series: list[int] = Field(default_factory=list)
    read_at: datetime | None = Field(
        default=None,
        description="As the page got it: what was changed since is not rejected unseen.",
    )
    analysed_at: datetime | None = Field(
        default=None, description="As the page got it: the decision is about this analysis."
    )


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
        description="Changed, confirmed or removed elsewhere meanwhile: the edit, merge or"
        " rejection had no effect. Negative for an entry of the series."
    )
