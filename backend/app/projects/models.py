from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

BookLanguage = Literal["de", "en"]


class StyleTargets(BaseModel):
    """Zahlenvorgaben für den Stil. Werden ab M2 mit dem Stilprofil ergänzt."""

    sentence_length_target: int = Field(default=14, ge=3, le=80)
    sentence_length_max: int = Field(default=30, ge=5, le=150)
    chapter_words: int = Field(default=3000, ge=300, le=20000)

    @model_validator(mode="after")
    def _target_not_above_max(self) -> "StyleTargets":
        if self.sentence_length_target > self.sentence_length_max:
            raise ValueError("sentence_length_target must not exceed sentence_length_max")
        return self


class StyleSource(BaseModel):
    item_id: int
    weight: float | None = Field(
        default=None, ge=0, le=10, description="Überschreibt das Gewicht aus der Bibliothek."
    )


class StyleProfile(BaseModel):
    """Stilprofil: gewählte Quellen, Wortlisten und die qualitative Stilrichtlinie."""

    sources: list[StyleSource] = Field(default_factory=list)
    preferred_words: list[str] = Field(default_factory=list)
    forbidden_words: list[str] = Field(default_factory=list)
    guideline: str = ""
    guideline_generated_at: datetime | None = None


class BookInfo(BaseModel):
    """Angaben für Titelei und Anhang des fertigen Buchs."""

    author: str = Field(default="", max_length=200)
    subtitle: str = Field(default="", max_length=300)
    copyright_year: int | None = Field(default=None, ge=1900, le=2200)
    imprint: str = Field(default="", description="Impressum, für KDP in Deutschland Pflicht.")
    acknowledgements: str = ""
    about_author: str = ""


class ProjectBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    language: BookLanguage = "de"
    description: str = ""
    style: StyleTargets = Field(default_factory=StyleTargets)
    naming_rules: list[str] = Field(
        default_factory=list,
        description="Freie Regeln für Namen, z.B. 'Figurennamen klingen skandinavisch'.",
    )
    style_profile: StyleProfile = Field(default_factory=StyleProfile)
    dictionary: list[str] = Field(
        default_factory=list,
        description="Eigene Wörter, die die Rechtschreibprüfung nicht anmerken soll.",
    )
    book: BookInfo = Field(default_factory=BookInfo)


class ProjectCreate(ProjectBase):
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    template_id: str | None = Field(default=None, description="Stilvorlage übernehmen.")


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    language: BookLanguage | None = None
    description: str | None = None
    style: StyleTargets | None = None
    naming_rules: list[str] | None = None
    style_profile: StyleProfile | None = None
    dictionary: list[str] | None = None
    book: BookInfo | None = None


class Project(ProjectBase):
    slug: str
    translation_of: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ScriptFile(BaseModel):
    name: str
    size: int
    updated_at: datetime
