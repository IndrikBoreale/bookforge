"""Suggest reader personas from the book's genre and its KDP listing (M21).

One cheap `complete_model` call (analysis model, effort low). The personas speak the
project language; English projects get readers from the US market.
"""

import re

from pydantic import BaseModel

from app.beta_readers import store
from app.beta_readers.models import (
    MAX_PERSONAS,
    Focus,
    Patience,
    Persona,
    PersonaFields,
    SuggestRequest,
)
from app.errors import AppError, conflict
from app.genres import service as genres
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.marketing import service as marketing
from app.projects import store as projects
from app.projects.models import Project
from app.prompts import load_prompts

T = load_prompts("beta_readers", "personas")

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


class _Persona(BaseModel):
    name: str
    portrait: str
    age_group: str
    reading_habits: str
    genre_expectations: str
    focus: list[Focus]
    pet_peeves: list[str]
    patience: Patience


class _Personas(BaseModel):
    personas: list[_Persona]


SCHEMA = strict_schema(_Personas)


class _Suggested(BaseModel):
    """The answer validated into the author's model (length limits the API does not
    enforce): a persona that does not fit is dropped."""

    personas: list[PersonaFields]


def _plain(html: str) -> str:
    return _SPACE.sub(" ", _TAG.sub(" ", html)).strip()


def _listing_section(slug: str, t: dict) -> str:
    """Blurb, keywords and categories from the KDP texts (M15), if present."""
    texts = marketing.get_texts(slug)
    lines = []
    if blurb := _plain(texts.blurb):
        lines.append(f"### {t['blurb']}\n\n{blurb}")
    if texts.keywords:
        lines.append(f"### {t['keywords']}\n\n" + ", ".join(texts.keywords))
    if texts.categories:
        lines.append(
            f"### {t['categories']}\n\n" + "\n".join(f"- {c.path}" for c in texts.categories)
        )
    return f"## {t['listing']}\n\n" + "\n\n".join(lines) if lines else ""


def _existing_section(personas: list[Persona], t: dict) -> str:
    if not personas:
        return ""
    lines = [f"- {p.name}: {p.portrait} ({t['patience']}: {p.patience})" for p in personas]
    return f"## {t['existing']}\n\n" + "\n".join(lines)


def build_prompt(project: Project, count: int, keep: list[Persona]) -> str:
    t = T[project.language]
    parts = [f"## {t['book']}\n\n{t['title']}: {project.title}"]
    if genre := genres.prompt_section(project):
        parts.append(f"## {t['genre']}\n\n{genre}")
    if listing := _listing_section(project.slug, t):
        parts.append(listing)
    if existing := _existing_section(keep, t):
        parts.append(existing)
    parts.append(t["task"].format(count=count))
    return "\n\n".join(parts)


def suggest(slug: str, request: SuggestRequest) -> list[Persona]:
    project = projects.get_project(slug)
    keep = [] if request.replace else store.list_personas(slug)
    if len(keep) + request.count > MAX_PERSONAS:
        raise conflict("beta.too_many_personas", max=MAX_PERSONAS)
    answer = complete_model(
        _Suggested,
        profile="beta_personas",
        system=T[project.language]["system"],
        prompt=build_prompt(project, request.count, keep),
        schema=SCHEMA,
        action="beta_personas",
        max_tokens=8000,
    )
    personas = answer.personas[: request.count]
    if not personas:
        raise AppError(502, "beta.no_suggestions")
    return store.store_suggestions(slug, personas, request.replace)
