"""M18 series: a series groups projects as volumes 1..n with shared settings and Bible."""

from datetime import UTC, datetime

from pydantic import BaseModel, Field

from app.bible.models import EntityBase, EntityType, Voice
from app.projects.models import (
    BookLanguage,
    Genre,
    GenreSettings,
    SharedField,
    StyleProfile,
    StyleTargets,
)

SLUG_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"


class SeriesBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    language: BookLanguage = "de"
    genre: Genre
    extra_genres: list[Genre] = Field(default_factory=list, description="Mixed-in genres.")
    # Shared with all volumes unless a volume overrides the field (Project.series_overrides).
    genre_settings: GenreSettings = Field(default_factory=GenreSettings)
    style: StyleTargets = Field(default_factory=StyleTargets)
    style_profile: StyleProfile = Field(default_factory=StyleProfile)
    naming_rules: list[str] = Field(default_factory=list)


class SeriesCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    slug: str | None = Field(default=None, pattern=SLUG_PATTERN)
    from_project: str | None = Field(
        default=None, description="Existing project that becomes volume 1 and seeds settings."
    )
    language: BookLanguage | None = None
    genre: Genre | None = None


class SeriesUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    extra_genres: list[Genre] | None = None
    genre_settings: GenreSettings | None = None
    style: StyleTargets | None = None
    style_profile: StyleProfile | None = None
    naming_rules: list[str] | None = None
    volumes: list[str] | None = Field(default=None, description="New order of the volumes.")


class Series(SeriesBase):
    slug: str
    volumes: list[str] = Field(default_factory=list, description="Project slugs in order.")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class VolumeInfo(BaseModel):
    number: int
    slug: str
    title: str
    chapters: int
    approved: int
    overrides: list[SharedField]
    imported: bool = False
    finished: bool = False
    summary: str
    summary_generated: bool
    summary_outdated: bool


class MissingVolume(BaseModel):
    number: int
    slug: str
    files_here: bool = Field(description="It is on this computer, but cannot be opened now.")


class SeriesDetail(Series):
    volume_info: list[VolumeInfo]
    missing_volumes: list[MissingVolume] = Field(
        default_factory=list,
        description="Volumes that are not on this computer, or cannot be opened.",
    )
    # Share of the series that is done (0..1): finished volumes count fully, others by
    # their approved chapters.
    progress: float = 0.0


class NoLongerSeen(BaseModel):
    """A volume and the names of the entries it saw until the volumes were put in another order."""

    slug: str
    entries: list[str]


class SeriesUpdated(SeriesDetail):
    no_longer_seen: list[NoLongerSeen]


class VolumeAdd(BaseModel):
    project: str = Field(pattern=SLUG_PATTERN)


class NextVolume(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    slug: str | None = Field(default=None, pattern=SLUG_PATTERN)


class FieldsRequest(BaseModel):
    fields: list[SharedField] | None = Field(default=None, description="None = all fields.")


class SummaryUpdate(BaseModel):
    summary: str


# --- Series Bible ------------------------------------------------------------


class EntityOverride(BaseModel):
    """A volume's own description of an entity for its time (e.g. a changed state)."""

    volume: str
    description: str
    attributes: dict[str, str] = Field(default_factory=dict)
    updated_at: datetime


class OverrideInput(BaseModel):
    description: str
    attributes: dict[str, str] = Field(default_factory=dict)


class SeriesEntityCreate(EntityBase):
    first_volume: int = Field(default=1, ge=1)
    # Sent with every chapter prompt of a volume, even when the chapter's plan does not name it
    always_include: bool = False


class SeriesEntityUpdate(BaseModel):
    type: EntityType | None = None
    name: str | None = Field(default=None, min_length=1, max_length=120)
    aliases: list[str] | None = None
    description: str | None = None
    attributes: dict[str, str] | None = None
    first_chapter: int | None = Field(default=None, ge=1)
    first_volume: int | None = Field(default=None, ge=1)
    always_include: bool | None = None
    voice: Voice | None = None


class SeriesEntity(EntityBase):
    id: int
    first_volume: int
    always_include: bool = False
    origin: str | None = None
    created_at: datetime
    updated_at: datetime
    overrides: list[EntityOverride] = Field(default_factory=list)


class VolumeEntity(SeriesEntity):
    """Series entity as a volume sees it: description and attributes with the
    override that applies at this volume."""

    base_description: str
    override_from: str | None = None


class PromoteResult(BaseModel):
    promoted: list[str]
    conflicts: list[str]
