"""Cases: a YAML file with a book and what is expected, next to the chapter text (.md).

    c01-hafenlicht.yaml   book, Bible, earlier chapters, one section per suite it serves
    c01-hafenlicht.md     the chapter text (none for a plan, whose text Claude writes)

A file serves every suite it has a section for (`entities`, `craft`, `timeline`, `approval`,
`passage`, `plan`, `draft`,
`cache`). README.md describes the fields.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from app.bible import store as bible
from app.bible.models import EntityCreate, EntityType
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate, ChapterUpdate
from app.projects import store as projects
from app.projects.models import BookLanguage, Genre, ProjectCreate, StyleProfile, StyleTargets
from app.timeline import store as timeline
from app.timeline.models import ConflictCategory, StateCreate, StateFields, TimelineUpdate

BUILT_IN = Path(__file__).parent / "cases"
Source = Literal["repo", "own", "all"]
CraftCategory = Literal[
    "tension", "show_tell", "pov", "pacing", "scene_goal", "dialogue", "genre", "other"
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BibleEntry(_Strict):
    type: EntityType
    name: str
    aliases: list[str] = []
    description: str = ""


class Earlier(_Strict):
    """An accepted chapter before the one the case is about, with the state at its end."""

    title: str
    summary: str
    time_anchor: str = ""
    duration: str = ""
    events: list[str] = []
    states: dict[str, StateFields] = {}


class ExpectedEntity(_Strict):
    """`names`: any of them counts, the first one is shown."""

    type: EntityType
    names: list[str] = Field(min_length=1)


class Entities(_Strict):
    expected: list[ExpectedEntity]
    # Names a careful reader may list or leave out: neither found nor a false alarm
    tolerated: list[str] = []


class Spot(_Strict):
    """A place in the text: one quote, or everything from `start` to the end of `end`."""

    start: str
    end: str = ""


class Weakness(Spot):
    id: str
    subtle: bool = False  # not visible at a glance; reported apart from the plain ones
    # A good editor could let it pass. It counts, but misses of it are listed on their own.
    arguable: bool = False
    categories: list[CraftCategory] = Field(min_length=1)
    note: str


class Contradiction(Spot):
    id: str
    subtle: bool = False
    arguable: bool = False
    categories: list[ConflictCategory] = Field(min_length=1)
    entity: str
    also: list[str] = []  # other figures a careful reader could name for it
    note: str


class Fact(_Strict):
    """A sentence states the fact if it has one wording of every group in `wordings`. One of
    `unless` in it, such as the wrong person before the verb, leaves it to the owner."""

    id: str
    fact: str
    critical: bool = False
    wordings: list[list[str]] = Field(min_length=1)
    unless: list[str] = []


class Passage(Spot):
    instruction: str


class CaseFile(_Strict):
    title: str
    language: BookLanguage = "de"
    genre: Genre
    style: str = ""
    script: str = ""
    bible: list[BibleEntry] = []
    earlier: list[Earlier] = []
    chapter_title: str = ""
    time_anchor: str = ""  # when the chapter is set, as the author entered it
    brief: str = ""
    entities: Entities | None = None
    craft: list[Weakness] | None = None
    timeline: list[Contradiction] | None = None
    approval: list[Fact] | None = None
    passage: Passage | None = None
    # What the plan leaves open, for the reader of a report; a plan case has no text
    plan: str = ""
    draft: str = ""  # the scene plan a draft follows
    # The scene plan of the cache suite; the file needs a text and a `passage` too
    cache: str = ""


@dataclass(frozen=True)
class Case:
    id: str
    book: CaseFile
    text: str

    @property
    def number(self) -> int:
        """The chapter the case is about."""
        return len(self.book.earlier) + 1


def span(text: str, spot: Spot) -> tuple[int, int]:
    """Where a spot is in the text; both quotes must occur exactly once."""
    for quote in filter(None, (spot.start, spot.end)):
        if text.count(quote) != 1:
            raise ValueError(f"must occur exactly once, not {text.count(quote)}x: {quote!r}")
    begin = text.index(spot.start)
    last = spot.end or spot.start
    end = text.index(last) + len(last)
    if end <= begin:
        raise ValueError(f"ends before it starts: {spot.start!r}")
    return begin, end


def read_case(path: Path) -> Case:
    book = CaseFile.model_validate(yaml.safe_load(path.read_text("utf-8")))
    text = path.with_suffix(".md")
    return Case(path.stem, book, text.read_text("utf-8").strip() if text.exists() else "")


def load(section: str, source: Source = "repo", own: Path | None = None) -> list[Case]:
    """Every case with a section `section`, in the order of the file names."""
    folders = []
    if source != "own":
        folders.append(BUILT_IN)
    if source != "repo" and own is not None and own.is_dir():
        folders.append(own)
    paths = [p for folder in folders for p in sorted(folder.glob("*.yaml"))]
    cases = [read_case(p) for p in paths]
    found = [c for c in cases if getattr(c.book, section) not in (None, "")]
    if len({c.id for c in found}) != len(found):
        raise ValueError("Two cases have the same file name.")
    return found


def pick(cases: Iterable[Case], only: list[str]) -> list[Case]:
    """`only`: beginnings of case names; empty keeps all."""
    return [c for c in cases if not only or c.id.startswith(tuple(only))]


# --- The case as a project in the throwaway data folder ----------------------------------


def create_project(case: Case, slug: str | None = None, script: str = "", words: int = 0) -> str:
    """Creates the book up to the chapter the case is about; returns its slug.
    `script` replaces the script of the case, `words` sets the length of its chapters."""
    book = case.book
    style = StyleTargets(chapter_words=words) if words else StyleTargets()
    slug = projects.create_project(
        ProjectCreate(
            title=book.title,
            slug=slug or case.id,
            language=book.language,
            genre=book.genre,
            style=style,
            style_profile=StyleProfile(guideline=book.style),
        )
    ).slug
    if script or book.script:
        projects.save_script_file(slug, "script.md", (script or book.script).encode())
    ids = {}
    for entry in book.bible:
        ids[entry.name] = bible.create_entity(slug, EntityCreate(**entry.model_dump())).id
    for number, earlier in enumerate(book.earlier, 1):
        chapters.create_chapter(slug, ChapterCreate(title=earlier.title))
        chapters.mark_approved(slug, number, earlier.summary)
        entry = TimelineUpdate(
            time_anchor=earlier.time_anchor,
            duration=earlier.duration,
            events=earlier.events,
            status="confirmed",
        )
        timeline.set_entry(slug, number, entry)
        for name, state in earlier.states.items():
            timeline.create_state(
                slug, number, StateCreate(entity_id=ids[name], **state.model_dump())
            )
    chapters.create_chapter(slug, ChapterCreate(title=book.chapter_title, brief=book.brief))
    if book.time_anchor:
        anchor = TimelineUpdate(time_anchor=book.time_anchor, status="confirmed")
        timeline.set_entry(slug, case.number, anchor)
    if case.text:
        chapters.add_version(slug, case.number, case.text, "generated")
    return slug


def set_scene_plan(slug: str, number: int, beats: str) -> None:
    chapters.update_chapter(slug, number, ChapterUpdate(beats=beats))
