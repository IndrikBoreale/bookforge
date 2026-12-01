"""Genre knowledge (fantasy, sci-fi) from the YAML files and the texts for Claude's context.

The YAML files contain the approved default guidelines. Per project, individual guidelines
can be deselected (genre_settings.disabled) and custom ones added (custom).
"""

from functools import cache
from pathlib import Path

import yaml
from pydantic import BaseModel

from app.errors import bad_request
from app.projects.models import Genre, GenreSettings, Project

DATA_DIR = Path(__file__).parent / "data"
GENRES: tuple[Genre, ...] = ("fantasy", "scifi")

LABELS = {
    "de": {
        "subgenre": "Subgenre und Ton",
        "guidelines": "Handwerksregeln",
        "language": "Sprache",
        "anglicisms": "Anglizismen",
        "review": "Achte zusätzlich auf diese Genre-Kriterien",
        "bible": "Für dieses Genre besonders wichtig in der Story Bible",
    },
    "en": {
        "subgenre": "Subgenre and tone",
        "guidelines": "Craft rules",
        "language": "Language",
        "anglicisms": "Loanwords and slang",
        "review": "Also check these genre criteria",
        "bible": "Especially important in the story bible for this genre",
    },
}


class Subgenre(BaseModel):
    id: str
    label: str
    tone: str


class Item(BaseModel):
    id: str
    text: str


class GenreInfo(BaseModel):
    genre: Genre
    language: str
    label: str
    subgenres: list[Subgenre]
    guidelines: list[Item]
    review_criteria: list[Item]
    bible_hints: list[str]
    language_notes: list[str]
    anglicisms: dict[str, str]


@cache
def load(genre: Genre, language: str) -> GenreInfo:
    if genre not in GENRES:
        raise bad_request("genre.unknown", genre=genre)
    path = DATA_DIR / f"{genre}.{language}.yaml"
    data = yaml.safe_load(path.read_text("utf-8"))
    return GenreInfo(genre=genre, language=language, **data)


def validate_settings(genre: Genre | None, settings: GenreSettings, language: str) -> None:
    if genre is None or settings.subgenre is None:
        return
    if settings.subgenre not in {s.id for s in load(genre, language).subgenres}:
        raise bad_request("genre.unknown_subgenre", subgenre=settings.subgenre)


def _fill(text: str, settings: GenreSettings) -> str:
    return text.replace("{info_dump_words}", str(settings.info_dump_words))


def active_guidelines(project: Project) -> list[str]:
    if project.genre is None:
        return []
    s = project.genre_settings
    info = load(project.genre, project.language)
    items = [_fill(g.text, s) for g in info.guidelines if g.id not in s.disabled]
    return items + [c for c in s.custom if c.strip()]


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


def prompt_section(project: Project) -> str:
    """Genre section for the system prompt. Empty for projects without a genre."""
    if project.genre is None:
        return ""
    lang = project.language
    labels = LABELS[lang]
    s = project.genre_settings
    info = load(project.genre, lang)
    parts = [f"**{info.label}**"]
    sub = next((x for x in info.subgenres if x.id == s.subgenre), None)
    if sub:
        parts.append(f"### {labels['subgenre']}\n\n{sub.tone}")
    guidelines = active_guidelines(project)
    if guidelines:
        parts.append(f"### {labels['guidelines']}\n\n{_bullets(guidelines)}")
    notes = [*info.language_notes, f"{labels['anglicisms']}: {info.anglicisms[s.anglicisms]}"]
    parts.append(f"### {labels['language']}\n\n{_bullets(notes)}")
    return "\n\n".join(parts)


def review_section(project: Project) -> str:
    """Review criteria of the genre for revision and the whole-book check."""
    if project.genre is None:
        return ""
    info = load(project.genre, project.language)
    criteria = [_fill(c.text, project.genre_settings) for c in info.review_criteria]
    return f"## {LABELS[project.language]['review']}\n\n{_bullets(criteria)}"


def bible_section(project: Project) -> str:
    if project.genre is None:
        return ""
    info = load(project.genre, project.language)
    return f"## {LABELS[project.language]['bible']}\n\n{_bullets(info.bible_hints)}"
