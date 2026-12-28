from datetime import UTC, datetime
from typing import Literal, get_args

from pydantic import BaseModel, Field, model_validator

BookLanguage = Literal["de", "en"]
# M9.2: fiction genres. Each has its data in app/genres/data/<id>.<lang>.yaml, plus an
# optional <id>.subgenres.<lang>.yaml with more subgenres.
Genre = Literal[
    "fantasy",
    "scifi",
    "crime",
    "thriller",
    "horror",
    "romance",
    "feelgood",
    "drama",
    "historical",
    "adventure",
    "humor",
    "youth",
]
GENRES: tuple[Genre, ...] = get_args(Genre)
# The local style model exists per family, not per genre (one adapter and port each).
# Related genres share a family; the genre YAMLs map each genre to one (`style_family`).
StyleFamily = Literal["fantasy", "scifi", "suspense", "romance", "literary", "light"]
STYLE_FAMILIES: tuple[StyleFamily, ...] = get_args(StyleFamily)
Spice = Literal["clean", "sensual", "explicit"]
Anglicisms = Literal["low", "medium", "high"]
# M18: project fields a series shares with its volumes (a volume can override each one).
SharedField = Literal["extra_genres", "genre_settings", "style", "style_profile", "naming_rules"]
SHARED_FIELDS: tuple[SharedField, ...] = (
    "extra_genres",
    "genre_settings",
    "style",
    "style_profile",
    "naming_rules",
)


class StyleTargets(BaseModel):
    """Numeric style targets. Extended with the style profile from M2 onwards."""

    sentence_length_target: int = Field(default=14, ge=3, le=80)
    sentence_length_max: int = Field(default=30, ge=5, le=150)
    chapter_words: int = Field(default=3000, ge=300, le=20000)

    @model_validator(mode="after")
    def _target_not_above_max(self) -> "StyleTargets":
        if self.sentence_length_target > self.sentence_length_max:
            raise ValueError("sentence_length_target must not exceed sentence_length_max")
        return self


class LengthLimits(BaseModel):
    """Optional length limits (e.g. a publisher's minimum). None = Claude decides freely."""

    book_words_min: int | None = Field(default=None, ge=1000, le=2_000_000)
    book_words_max: int | None = Field(default=None, ge=1000, le=2_000_000)
    chapter_words_min: int | None = Field(default=None, ge=100, le=50_000)
    chapter_words_max: int | None = Field(default=None, ge=100, le=50_000)
    chapters_min: int | None = Field(default=None, ge=1, le=200)
    chapters_max: int | None = Field(default=None, ge=1, le=200)

    @model_validator(mode="after")
    def _min_not_above_max(self) -> "LengthLimits":
        for name in ("book_words", "chapter_words", "chapters"):
            low, high = getattr(self, f"{name}_min"), getattr(self, f"{name}_max")
            if low is not None and high is not None and low > high:
                raise ValueError(f"{name}_min must not exceed {name}_max")
        return self


class StyleSource(BaseModel):
    item_id: int
    weight: float | None = Field(
        default=None, ge=0, le=10, description="Überschreibt das Gewicht aus der Bibliothek."
    )


class StyleProfile(BaseModel):
    """Style profile: selected sources, word lists and the qualitative style guide."""

    sources: list[StyleSource] = Field(default_factory=list)
    preferred_words: list[str] = Field(default_factory=list)
    forbidden_words: list[str] = Field(default_factory=list)
    guideline: str = ""
    guideline_generated_at: datetime | None = None


class ContextBudget(BaseModel):
    """How much of the earlier book goes into each chapter prompt (generation/recap.py)."""

    recent_chapters: int = Field(
        default=5, ge=1, le=50, description="Earlier chapters sent with their full summary."
    )
    recap_every: int = Field(
        default=5, ge=1, le=50, description="Chapters after which the story recap is condensed."
    )


TrimSize = Literal["5x8", "5.06x7.81", "5.25x8", "5.5x8.5", "6x9"]
Paper = Literal["white", "cream"]


class PrintSettings(BaseModel):
    """Paperback layout for KDP Print (feature 1); trim sizes in inches, as KDP lists them."""

    trim: TrimSize = "5.5x8.5"
    font_size: float = Field(default=11, ge=9, le=14)
    paper: Paper = "cream"


class BookInfo(BaseModel):
    """Details for the front matter and back matter of the finished book."""

    author: str = Field(default="", max_length=200)
    subtitle: str = Field(default="", max_length=300)
    copyright_year: int | None = Field(default=None, ge=1900, le=2200)
    imprint: str = Field(default="", description="Impressum, für KDP in Deutschland Pflicht.")
    acknowledgements: str = ""
    about_author: str = ""
    print: PrintSettings = Field(default_factory=PrintSettings)


class GenreSettings(BaseModel):
    """Project settings for the genre. The default guidelines live in app/genres/data."""

    subgenre: str | None = Field(default=None, max_length=40)
    anglicisms: Anglicisms = "medium"
    info_dump_words: int = Field(default=120, ge=40, le=400)
    spice: Spice = Field(
        default="sensual", description="Romance only: how explicit intimate scenes are."
    )
    disabled: list[str] = Field(
        default_factory=list, description="IDs abgewählter Standard-Richtlinien."
    )
    custom: list[str] = Field(default_factory=list, description="Eigene Zusatzregeln.")
    extra_subgenres: dict[str, str] = Field(
        default_factory=dict,
        description="Subgenre per mixed-in genre, e.g. {'scifi': 'cyberpunk'}.",
    )


class ProjectBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    language: BookLanguage = "de"
    genre: Genre | None = Field(default=None, description="None nur bei Altprojekten.")
    extra_genres: list[Genre] = Field(
        default_factory=list,
        description="Mixed-in genres (e.g. LitRPG: fantasy with sci-fi elements). The main "
        "genre still decides the style model family.",
    )
    genre_settings: GenreSettings = Field(default_factory=GenreSettings)
    description: str = ""
    style: StyleTargets = Field(default_factory=StyleTargets)
    length: LengthLimits = Field(default_factory=LengthLimits)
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
    context: ContextBudget = Field(default_factory=ContextBudget)

    @model_validator(mode="after")
    def _normalize_extra_genres(self) -> "ProjectBase":
        # Without a main genre there is nothing to mix into; no duplicates, not the main genre
        extras = [] if self.genre is None else self.extra_genres
        self.extra_genres = [
            g for i, g in enumerate(extras) if g != self.genre and g not in extras[:i]
        ]
        subs = self.genre_settings.extra_subgenres
        if any(g not in self.extra_genres for g in subs):
            self.genre_settings.extra_subgenres = {
                g: s for g, s in subs.items() if g in self.extra_genres
            }
        return self

    @property
    def genres(self) -> list[Genre]:
        """Main genre first, then the mixed-in genres. Empty for older projects."""
        return [] if self.genre is None else [self.genre, *self.extra_genres]


class ProjectCreate(ProjectBase):
    genre: Genre
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")
    template_id: str | None = Field(default=None, description="Stilvorlage übernehmen.")


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    language: BookLanguage | None = None
    genre: Genre | None = None
    extra_genres: list[Genre] | None = None
    genre_settings: GenreSettings | None = None
    description: str | None = None
    style: StyleTargets | None = None
    length: LengthLimits | None = None
    naming_rules: list[str] | None = None
    style_profile: StyleProfile | None = None
    dictionary: list[str] | None = None
    book: BookInfo | None = None
    context: ContextBudget | None = None
    finished: bool | None = None


class Project(ProjectBase):
    slug: str
    translation_of: str | None = None
    # M31: a plot variant knows its original, the chapter it branches at and since when.
    variant_of: str | None = None
    branch_from: int | None = None
    branched_at: datetime | None = None
    # M18: series membership is resolved from data/series on every read.
    series: str | None = None
    volume: int | None = None
    series_overrides: list[SharedField] = Field(default_factory=list)
    # The text was imported from a finished book (series import), not written in BookForge.
    imported: bool = False
    # Marked finished by the author: no "continue writing", counts fully in series progress.
    finished: bool = False
    # M33: changes with the cover picture, None without one; read from the file, never written
    # to project.yaml (`store.write_file`).
    cover: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ScriptFile(BaseModel):
    name: str
    size: int
    updated_at: datetime
