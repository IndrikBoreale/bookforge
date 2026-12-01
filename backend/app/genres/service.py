"""Genre knowledge (fantasy, sci-fi) from the YAML files and the texts for Claude's context.

The YAML files contain the approved default guidelines. Per project, individual guidelines
can be deselected (genre_settings.disabled) and custom ones added (custom).

Mixed genres: a project has one main genre and optionally mixed-in genres (extra_genres),
e.g. LitRPG as fantasy with sci-fi elements. The guidelines of all genres are combined; a
guideline whose ID already exists in an earlier genre is skipped. Deselected guidelines of
mixed-in genres are stored as "<genre>:<id>", those of the main genre as plain "<id>".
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
        "blend": "Genremix",
        "blend_text": (
            "Dieses Buch mischt bewusst Genres: {main} als Grundlage, dazu Elemente aus {extras}. "
            "Die Richtlinien aller Genres gelten gemeinsam. Wo eine Regel Elemente des anderen "
            "Genres ausschließen würde (etwa keine Technik-Metaphern in Fantasy oder keine Magie "
            "in Science Fiction), gilt sie nur, soweit die Welt laut Story Bible diese Elemente "
            "nicht etabliert. Beide Seiten folgen denselben festen Regeln der Welt."
        ),
    },
    "en": {
        "subgenre": "Subgenre and tone",
        "guidelines": "Craft rules",
        "language": "Language",
        "anglicisms": "Loanwords and slang",
        "review": "Also check these genre criteria",
        "bible": "Especially important in the story bible for this genre",
        "blend": "Genre blend",
        "blend_text": (
            "This book deliberately blends genres: {main} as the foundation, with elements of "
            "{extras}. The guidelines of all genres apply together. Where a rule would exclude "
            "elements of the other genre (for example no technology metaphors in fantasy or no "
            "magic in science fiction), it applies only as far as the story bible does not "
            "establish those elements in this world. Both sides follow the same fixed rules of "
            "the world."
        ),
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


def validate_settings(
    genre: Genre | None,
    settings: GenreSettings,
    language: str,
    extra_genres: list[Genre] | None = None,
) -> None:
    if genre is None:
        return
    if settings.subgenre is not None and settings.subgenre not in {
        s.id for s in load(genre, language).subgenres
    }:
        raise bad_request("genre.unknown_subgenre", subgenre=settings.subgenre)
    for extra, sub in settings.extra_subgenres.items():
        if extra not in (extra_genres or []):
            raise bad_request("genre.unknown", genre=extra)
        if sub not in {s.id for s in load(extra, language).subgenres}:
            raise bad_request("genre.unknown_subgenre", subgenre=sub)


def _fill(text: str, settings: GenreSettings) -> str:
    return text.replace("{info_dump_words}", str(settings.info_dump_words))


def disabled_key(project: Project, genre: Genre, item_id: str) -> str:
    """Key in genre_settings.disabled: plain ID for the main genre, "<genre>:<id>" otherwise."""
    return item_id if genre == project.genre else f"{genre}:{item_id}"


def _subgenre(project: Project, genre: Genre, info: GenreInfo) -> Subgenre | None:
    s = project.genre_settings
    sub_id = s.subgenre if genre == project.genre else s.extra_subgenres.get(genre)
    return next((x for x in info.subgenres if x.id == sub_id), None)


def _merged(project: Project, attr: str) -> list[tuple[Genre, Item]]:
    """Items of all project genres, main genre first; repeated IDs only once."""
    seen: set[str] = set()
    result = []
    for genre in project.genres:
        for item in getattr(load(genre, project.language), attr):
            if item.id not in seen:
                seen.add(item.id)
                result.append((genre, item))
    return result


def active_guidelines(project: Project) -> list[str]:
    if project.genre is None:
        return []
    s = project.genre_settings
    items = [
        _fill(g.text, s)
        for genre, g in _merged(project, "guidelines")
        if disabled_key(project, genre, g.id) not in s.disabled
    ]
    return items + [c for c in s.custom if c.strip()]


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


def _unique(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def label(project: Project) -> str:
    """Genre label, for mixed genres e.g. "Fantasy + Science Fiction"."""
    return " + ".join(load(g, project.language).label for g in project.genres)


def prompt_section(project: Project) -> str:
    """Genre section for the system prompt. Empty for projects without a genre."""
    if project.genre is None:
        return ""
    lang = project.language
    labels = LABELS[lang]
    s = project.genre_settings
    infos = [load(g, lang) for g in project.genres]
    main = infos[0]
    parts = [f"**{label(project)}**"]
    if len(infos) > 1:
        extras = ", ".join(i.label for i in infos[1:])
        text = labels["blend_text"].format(main=main.label, extras=extras)
        parts.append(f"### {labels['blend']}\n\n{text}")
    tones = [sub.tone for i in infos if (sub := _subgenre(project, i.genre, i))]
    if tones:
        parts.append(f"### {labels['subgenre']}\n\n" + "\n\n".join(tones))
    guidelines = active_guidelines(project)
    if guidelines:
        parts.append(f"### {labels['guidelines']}\n\n{_bullets(guidelines)}")
    notes = _unique([n for i in infos for n in i.language_notes])
    notes.append(f"{labels['anglicisms']}: {main.anglicisms[s.anglicisms]}")
    parts.append(f"### {labels['language']}\n\n{_bullets(notes)}")
    return "\n\n".join(parts)


def review_section(project: Project) -> str:
    """Review criteria of the genre(s) for revision and the whole-book check."""
    if project.genre is None:
        return ""
    s = project.genre_settings
    criteria = [_fill(c.text, s) for _, c in _merged(project, "review_criteria")]
    return f"## {LABELS[project.language]['review']}\n\n{_bullets(criteria)}"


def bible_section(project: Project) -> str:
    if project.genre is None:
        return ""
    hints = _unique([h for g in project.genres for h in load(g, project.language).bible_hints])
    return f"## {LABELS[project.language]['bible']}\n\n{_bullets(hints)}"
