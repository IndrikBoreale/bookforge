"""Genre knowledge from the YAML files and the texts for Claude's context.

The YAML files contain the approved default guidelines. Per project, individual guidelines
can be deselected (genre_settings.disabled) and custom ones added (custom).

Mixed genres: a project has one main genre and optionally mixed-in genres (extra_genres),
e.g. LitRPG as fantasy with sci-fi elements. The guidelines of all genres are combined; a
guideline whose ID already exists in an earlier genre is skipped. Deselected guidelines of
mixed-in genres are stored as "<genre>:<id>", those of the main genre as plain "<id>".

Subgenres can bring their own guidelines, review criteria, bible hints and language notes
(M9.2). They follow the genre's items when that subgenre is selected, with the ID
"<subgenre>.<id>", so deselection works the same way. An item with `replaces: true` takes the
place of the genre's item with the same ID instead, e.g. a softer price of magic, and keeps
that ID, so the same key deselects it.

A review criterion with `rule: <id>` checks that guideline of the same genre (or subgenre) and
only counts while the guideline is on.

Recipes (recipes.<lang>.yaml) describe styles without a genre of their own as a combination
of catalogue entries, e.g. erotica = romance (contemporary) with explicit spice. They can also
deselect guidelines and bring custom ones; both end up in the project's genre settings, where
the author can change them.
"""

from collections.abc import Container
from functools import cache
from pathlib import Path

from pydantic import BaseModel, Field

from app import jsonfile
from app.errors import bad_request
from app.projects.models import (
    GENRES,
    BookLanguage,
    Genre,
    GenreSettings,
    Project,
    Spice,
    StyleFamily,
)
from app.prompts import load_prompts

DATA_DIR = Path(__file__).parent / "data"
LANGUAGES: tuple[BookLanguage, ...] = ("de", "en")

LABELS = load_prompts("genres")
GENRE_FILES = {(g, lang): DATA_DIR / f"{g}.{lang}.yaml" for g in GENRES for lang in LANGUAGES}
# Optional part file with more subgenres, so a genre file stays under the size limit
SUBGENRE_FILES = {
    (g, lang): DATA_DIR / f"{g}.subgenres.{lang}.yaml" for g in GENRES for lang in LANGUAGES
}
RECIPE_FILES = {lang: DATA_DIR / f"recipes.{lang}.yaml" for lang in LANGUAGES}


class Item(BaseModel):
    id: str
    text: str
    rule: str | None = Field(
        default=None, description="Review criteria only: ID of the guideline it checks."
    )
    replaces: bool = Field(
        default=False, description="Subgenres only: replaces the genre's item with this ID."
    )


class Subgenre(BaseModel):
    id: str
    label: str
    tone: str
    guidelines: list[Item] = []
    review_criteria: list[Item] = []
    bible_hints: list[str] = []
    language_notes: list[str] = []


class GenreInfo(BaseModel):
    genre: Genre
    language: str
    label: str
    description: str
    style_family: StyleFamily | None = None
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
    # The path comes from a fixed table, never from the request values themselves
    path = GENRE_FILES.get((genre, language))
    if path is None:
        raise bad_request("genre.unknown_language", language=language)
    data = jsonfile.load_yaml(path.read_text("utf-8"))
    part = SUBGENRE_FILES[(genre, language)]
    if part.exists():
        extra = jsonfile.load_yaml(part.read_text("utf-8"))
        if set(extra) != {"subgenres"}:
            raise ValueError(f"{part.name} may only contain the key 'subgenres'")
        data["subgenres"] = data["subgenres"] + extra["subgenres"]
    return GenreInfo(genre=genre, language=language, **data)


class RecipeSettings(BaseModel):
    spice: Spice | None = None
    disabled: list[str] = Field(
        default=[], description="Deselected guidelines, with the keys of `disabled_key`."
    )
    custom: list[str] = Field(default=[], description="Custom guidelines, in the book language.")


class GenreRecipe(BaseModel):
    id: str
    label: str
    description: str
    genre: Genre
    subgenre: str | None = None
    extras: dict[Genre, str | None] = {}
    settings: RecipeSettings = RecipeSettings()
    summary: str = ""


def _part(genre: Genre, subgenre: str | None, language: str) -> str:
    info = load(genre, language)
    sub = next((s.label for s in info.subgenres if s.id == subgenre), None)
    return f"{info.label} ({sub})" if sub else info.label


@cache
def recipes(language: str) -> tuple[GenreRecipe, ...]:
    """Combination recipes with a summary like "Crime (Classic Whodunit) + Horror"."""
    # The path comes from a fixed table, never from the request value itself
    path = RECIPE_FILES.get(language)
    if path is None:
        raise bad_request("genre.unknown_language", language=language)
    data = jsonfile.load_yaml(path.read_text("utf-8"))
    result = []
    for raw in data["recipes"]:
        r = GenreRecipe(**raw)
        parts = [(r.genre, r.subgenre), *r.extras.items()]
        r.summary = " + ".join(_part(g, sub, language) for g, sub in parts)
        result.append(r)
    return tuple(result)


def translate_rules(rules: list[str], language: str, target: str) -> list[str]:
    """Custom rules with the text of a recipe get it from the recipe file of `target`. Any other
    is the author's own and stays as it is."""
    there = {r.id: r.settings.custom for r in recipes(target)}
    texts = {
        text: translated
        for r in recipes(language)
        for text, translated in zip(r.settings.custom, there[r.id], strict=True)
    }
    return [texts.get(rule.strip(), rule) for rule in rules]


def family_of(genre: Genre) -> StyleFamily | None:
    """Style model family of a genre; None means no local style model."""
    return load(genre, "en").style_family


def style_family(project: Project) -> StyleFamily | None:
    """The main genre decides which style model a project uses (None = none)."""
    return None if project.genre is None else family_of(project.genre)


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


def _fill(text: str, settings: GenreSettings, language: str) -> str:
    text = text.replace("{info_dump_words}", str(settings.info_dump_words))
    return text.replace("{spice}", LABELS[language]["spice"][settings.spice])


def disabled_key(project: Project, genre: Genre, item_id: str) -> str:
    """Key in genre_settings.disabled: plain ID for the main genre, "<genre>:<id>" otherwise."""
    return item_id if genre == project.genre else f"{genre}:{item_id}"


def _subgenre(project: Project, genre: Genre, info: GenreInfo) -> Subgenre | None:
    s = project.genre_settings
    sub_id = s.subgenre if genre == project.genre else s.extra_subgenres.get(genre)
    return next((x for x in info.subgenres if x.id == sub_id), None)


def _items(project: Project, genre: Genre, attr: str) -> list[Item]:
    """The genre's items, then those of its selected subgenre as "<subgenre>.<id>".

    A subgenre item that replaces one of the genre takes its place and its ID."""
    info = load(genre, project.language)
    items: list[Item] = list(getattr(info, attr))
    if sub := _subgenre(project, genre, info):
        own: list[Item] = getattr(sub, attr)
        replaced = {i.id: i for i in own if i.replaces}
        items = [replaced.get(i.id, i) for i in items]
        for i in own:
            if not i.replaces:
                rule = f"{sub.id}.{i.rule}" if i.rule else None
                items.append(Item(id=f"{sub.id}.{i.id}", text=i.text, rule=rule))
    return items


def _texts(project: Project, attr: str) -> list[str]:
    """Bible hints or language notes of all genres and their selected subgenres."""
    result = []
    for genre in project.genres:
        info = load(genre, project.language)
        result += getattr(info, attr)
        if sub := _subgenre(project, genre, info):
            result += getattr(sub, attr)
    return _unique(result)


def _merged(
    project: Project, attr: str, rules: Container[str] | None = None
) -> list[tuple[Genre, Item]]:
    """Items of all project genres, main genre first; repeated IDs only once.

    With `rules`, items that check another rule are left out before repeated IDs are, so the
    same criterion of the next genre can take their place."""
    seen: set[str] = set()
    result = []
    for genre in project.genres:
        for item in _items(project, genre, attr):
            unchecked = rules is not None and item.rule is not None and item.rule not in rules
            if item.id not in seen and not unchecked:
                seen.add(item.id)
                result.append((genre, item))
    return result


def _guidelines(project: Project) -> list[Item]:
    """The default guidelines the author has not deselected."""
    disabled = project.genre_settings.disabled
    return [
        g
        for genre, g in _merged(project, "guidelines")
        if disabled_key(project, genre, g.id) not in disabled
    ]


def active_guidelines(project: Project) -> list[str]:
    if project.genre is None:
        return []
    s = project.genre_settings
    items = [_fill(g.text, s, project.language) for g in _guidelines(project)]
    return items + [c for c in s.custom if c.strip()]


def active_criteria(project: Project) -> list[str]:
    """Review criteria of all genres, without those whose guideline is deselected."""
    rules = {g.id for g in _guidelines(project)}
    s = project.genre_settings
    criteria = _merged(project, "review_criteria", rules)
    return [_fill(c.text, s, project.language) for _, c in criteria]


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
    notes = _texts(project, "language_notes")
    notes.append(f"{labels['anglicisms']}: {main.anglicisms[s.anglicisms]}")
    parts.append(f"### {labels['language']}\n\n{_bullets(notes)}")
    return "\n\n".join(parts)


def review_section(project: Project) -> str:
    """Review criteria of the genre(s) for revision and the whole-book check."""
    if project.genre is None:
        return ""
    criteria = active_criteria(project)
    if not criteria:
        return ""
    return f"## {LABELS[project.language]['review']}\n\n{_bullets(criteria)}"


def bible_section(project: Project) -> str:
    if project.genre is None:
        return ""
    hints = _texts(project, "bible_hints")
    return f"## {LABELS[project.language]['bible']}\n\n{_bullets(hints)}"
