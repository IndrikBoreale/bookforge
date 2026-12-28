"""M29: the book in one picture: chapters against characters, plot threads and setups.

Gathered without Claude, as soon as there is an outline. A character appears in a chapter
when the chapter's current text names it (name or alias, counted; in German books also the
genitive, "Bartos", "Max'") or the timeline records a state for it there. For a chapter without
a text, what its outline entry names counts as planned.
Threads show their recorded events and planned chapters, setups where they were planted
and paid off; a setup still open after its planned payoff chapter is written is overdue.
Unconfirmed proposals are marked and never overdue.
"""

import re

from pydantic import BaseModel

from app.bible import store as bible
from app.chapters import store as chapters
from app.chapters.models import ChapterStatus
from app.outline import store
from app.outline.models import SetupStatus, ThreadStatus
from app.projects import store as projects
from app.timeline import store as timeline

MAX_CHARACTERS = 30


class MatrixChapter(BaseModel):
    number: int
    title: str
    status: ChapterStatus | None  # None: only planned in the outline, not created yet
    written: bool


class CharacterRow(BaseModel):
    entity_id: int
    name: str
    # Mentions per chapter number (only chapters with at least one)
    mentions: dict[int, int]
    # Chapters with a timeline state of the character
    states: list[int]
    # Chapters without a text whose outline entry names the character
    planned: list[int]


class LaneEvent(BaseModel):
    chapter: int
    kind: ThreadStatus


class ThreadLane(BaseModel):
    id: int
    title: str
    proposed: bool
    status: ThreadStatus
    events: list[LaneEvent]
    planned_open_chapter: int | None
    planned_resolve_chapter: int | None


class SetupMark(BaseModel):
    id: int
    description: str
    proposed: bool
    status: SetupStatus
    planted_chapter: int | None
    payoff_chapter: int | None
    resolved_chapter: int | None
    # Still planted although its planned payoff chapter is already written
    overdue: bool


class StoryMatrix(BaseModel):
    chapters: list[MatrixChapter]
    characters: list[CharacterRow]
    threads: list[ThreadLane]
    setups: list[SetupMark]


def _genitive_suffix(name: str) -> str:
    """German genitive: "Bartos", and "Max'" for names ending in an s sound."""
    return "['’]?" if name[-1].lower() in "sxzß" else "s?"


def name_pattern(names: list[str], german: bool) -> re.Pattern[str] | None:
    names = sorted({n.strip() for n in names if n.strip()}, key=len, reverse=True)
    if not names:
        return None
    forms = [re.escape(n) + (_genitive_suffix(n) if german else "") for n in names]
    return re.compile(r"(?<!\w)(?:" + "|".join(forms) + r")(?!\w)")


def build(slug: str) -> StoryMatrix:
    german = projects.get_project(slug).language == "de"
    created = {c.number: c for c in chapters.list_chapters(slug)}
    entries = {e.number: e for e in store.get_outline(slug).entries}
    texts = {n: chapters.current_content(slug, n) for n in created}
    written = [n for n, text in texts.items() if text.strip()]
    last_written = max(written, default=0)
    plans = {
        n: "\n".join([e.title, e.pov, e.goal, e.events, e.notes])
        for n, e in entries.items()
        if n not in written
    }

    states: dict[int, set[int]] = {}
    for state in timeline.list_states(slug):
        states.setdefault(state.entity_id, set()).add(state.chapter)

    rows = []
    for entity in bible.visible_entities(slug, "character"):
        if entity.status != "confirmed":
            continue
        pattern = name_pattern([entity.name, *entity.aliases], german)
        mentions = {}
        for number, text in texts.items():
            count = len(pattern.findall(text)) if pattern and text else 0
            if count:
                mentions[number] = count
        seen = sorted(states.get(entity.id, ()))
        planned = [n for n, text in plans.items() if pattern and pattern.search(text)]
        if mentions or seen or planned:
            rows.append(
                CharacterRow(
                    entity_id=entity.id,
                    name=entity.name,
                    mentions=mentions,
                    states=seen,
                    planned=planned,
                )
            )
    # Most present first, then most planned; the first appearance breaks ties
    rows.sort(
        key=lambda r: (
            -sum(r.mentions.values()),
            -len(r.planned),
            min([*r.mentions, *r.states, *r.planned]),
            r.name,
        )
    )

    threads = [
        ThreadLane(
            id=t.id,
            title=t.title,
            proposed=t.proposed,
            status=t.status,
            events=[LaneEvent(chapter=e.chapter, kind=e.kind) for e in t.events],
            planned_open_chapter=t.planned_open_chapter,
            planned_resolve_chapter=t.planned_resolve_chapter,
        )
        for t in store.list_threads(slug)
    ]
    setups = [
        SetupMark(
            id=s.id,
            description=s.description,
            proposed=s.proposed,
            status=s.status,
            planted_chapter=s.planted_chapter,
            payoff_chapter=s.payoff_chapter,
            resolved_chapter=s.resolved_chapter,
            overdue=not s.proposed
            and s.status == "planted"
            and s.payoff_chapter is not None
            and s.payoff_chapter <= last_written,
        )
        for s in store.list_setups(slug)
    ]
    return StoryMatrix(
        chapters=[
            MatrixChapter(
                number=n,
                title=(created[n].title if n in created else "")
                or (entries[n].title if n in entries else ""),
                status=created[n].status if n in created else None,
                written=n in written,
            )
            for n in sorted({*created, *entries})
        ],
        characters=rows[:MAX_CHARACTERS],
        threads=threads,
        setups=setups,
    )
