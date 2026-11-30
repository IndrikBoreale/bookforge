from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

BookLanguage = Literal["de", "en"]


class StyleTargets(BaseModel):
    """Zahlenvorgaben für den Stil. Werden ab M2 mit dem Stilprofil ergänzt."""

    sentence_length_target: int = Field(default=14, ge=3, le=80)
    sentence_length_max: int = Field(default=30, ge=5, le=150)

    @model_validator(mode="after")
    def _target_not_above_max(self) -> "StyleTargets":
        if self.sentence_length_target > self.sentence_length_max:
            raise ValueError("sentence_length_target must not exceed sentence_length_max")
        return self


class ProjectBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    language: BookLanguage = "de"
    description: str = ""
    style: StyleTargets = Field(default_factory=StyleTargets)
    naming_rules: list[str] = Field(
        default_factory=list,
        description="Freie Regeln für Namen, z.B. 'Figurennamen klingen skandinavisch'.",
    )


class ProjectCreate(ProjectBase):
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9-]{0,62}$")


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    language: BookLanguage | None = None
    description: str | None = None
    style: StyleTargets | None = None
    naming_rules: list[str] | None = None


class Project(ProjectBase):
    slug: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ScriptFile(BaseModel):
    name: str
    size: int
    updated_at: datetime
