from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.projects.models import Project
from app.series.models import SeriesEntity

ARCHIVE_FORMAT = "bookforge-project"
# Raise when the archive layout changes in a way older versions cannot read.
FORMAT_VERSION = 1

BackupReason = Literal["manual", "auto", "pre-restore", "pre-discard", "pre-adopt"]


class ManifestProject(BaseModel):
    slug: str
    title: str
    language: str
    genre: str | None = None
    translation_of: str | None = None


class ManifestSource(BaseModel):
    """Style source with the identifiers needed to find it in another library."""

    item_id: int
    sync_id: str | None = None
    fingerprint: str | None = None
    title: str = ""
    kind: str = ""
    weight: float | None = None


class ManifestFile(BaseModel):
    path: str
    size: int
    sha256: str


class ManifestStats(BaseModel):
    chapters: int = 0
    approved: int = 0
    versions: int = 0
    entities: int = 0
    words: int = 0


class ManifestSeries(BaseModel):
    """M18: the series the project is a volume of; its folder is archived under series/."""

    slug: str
    title: str
    volume: int
    volumes: list[str] = Field(description="All volume slugs of the series, in order.")
    style_sources: list[ManifestSource] = Field(default_factory=list)
    files: list[ManifestFile] = Field(default_factory=list)


class ArchivedEntries(BaseModel):
    """The entries of a series as a project saw them when it was archived. For a plot variant
    (M31) or a translation they are `series_entries.json`, because its archive holds no series
    folder."""

    title: str
    volumes: list[str]
    entries: list[SeriesEntity]


class Manifest(BaseModel):
    format: str
    format_version: int
    app_version: str
    created_at: datetime
    reason: BackupReason = "manual"
    device: str = ""
    project: ManifestProject
    stats: ManifestStats = Field(default_factory=ManifestStats)
    tables: dict[str, int] = Field(default_factory=dict)
    style_sources: list[ManifestSource] = Field(default_factory=list)
    files: list[ManifestFile] = Field(default_factory=list)
    series: ManifestSeries | None = None


class Notice(BaseModel):
    """Warning after a restore, translated in the UI like errors."""

    code: str
    params: dict = Field(default_factory=dict)


class BackupFailure(Notice):
    """An automatic backup that failed; code and parameters are those of the error."""

    at: datetime = Field(description="When it began.")


class BackupStatus(BaseModel):
    failure: BackupFailure | None = Field(
        default=None, description="The last automatic backup, if it failed and none worked since."
    )
    running: bool = Field(
        default=False, description="An approval or its steps, so a backup may still fail."
    )


class ExistingProject(BaseModel):
    """The project an import would replace."""

    title: str
    created_at: datetime
    other_book: bool = Field(description="Not the book in the archive, see `BackupInfo`.")


class ArchiveInfo(BaseModel):
    """Result of inspecting an uploaded archive before importing it."""

    manifest: Manifest
    exists: bool
    suggested_slug: str
    book_created_at: datetime | None = Field(
        description="When the project in the archive was created; None if unknown."
    )
    existing: ExistingProject | None = None


class RestoreResult(BaseModel):
    project: Project
    replaced: bool
    warnings: list[Notice] = Field(default_factory=list)
    safety_backup: str | None = Field(
        default=None, description="Backup of the replaced project, taken before the restore."
    )


class BackupSettings(BaseModel):
    enabled: bool = True
    folder: str = Field(default="", description="Empty = data/backups.")
    keep: int = Field(default=10, ge=1, le=500)


class BackupSettingsOut(BackupSettings):
    resolved_folder: str


class BackupInfo(BaseModel):
    name: str
    created_at: datetime
    reason: BackupReason
    size: int
    chapters: int
    approved: int
    words: int
    title: str = Field(description="Title of the book when it was backed up.")
    book_created_at: datetime | None = Field(
        description="When the project in the backup was created; None if unknown."
    )
    other_book: bool = Field(
        description="Not a backup of this project, but of another one with the same slug, or "
        "unknown which. Told by the creation time, since a title can change."
    )


class RestoreRequest(BaseModel):
    mode: Literal["replace", "copy"] = "replace"
    other_book: bool = Field(
        default=False, description="Confirms replacing the project with another book."
    )
