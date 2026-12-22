"""M29: what the author needs to know before writing a chapter, gathered without Claude.

The end of the previous chapter, the plot threads and setups whose planned chapter is this
one (or already past), where the characters of this chapter stand (M12 timeline states),
and the latest activity on the chapter.
"""

import re
from typing import Literal

from pydantic import BaseModel

from app.activity import service as activity
from app.activity.models import ActivityEvent
from app.bible import store as bible
from app.chapters import store as chapters
from app.outline import store as outline
from app.outline.models import ThreadStatus
from app.timeline import store as timeline
from app.timeline.models import MergedState

ENDING_WORDS = 60
MAX_CHARACTERS = 8
MAX_ACTIVITY = 5
ACTIVITY_WINDOW = 200  # newest project events searched for this chapter

Due = Literal["due", "overdue"]


class PreviousChapter(BaseModel):
    number: int
    title: str
    summary: str
    ending: str


class DueThread(BaseModel):
    id: int
    title: str
    status: ThreadStatus
    due: Due


class DueSetup(BaseModel):
    id: int
    description: str
    payoff: str
    planted_chapter: int | None
    due: Due


class Briefing(BaseModel):
    chapter: int
    previous: PreviousChapter | None
    time_anchor: str
    threads: list[DueThread]
    setups: list[DueSetup]
    # Characters named in the chapter's title, notes or scene plan; if none, all with a state
    characters: list[MergedState]
    activity: list[ActivityEvent]


def _due(planned: int | None, number: int) -> Due | None:
    if planned is None or planned > number:
        return None
    return "due" if planned == number else "overdue"


def _ending(text: str) -> str:
    tokens = text.split()
    return text.strip() if len(tokens) <= ENDING_WORDS else "… " + " ".join(tokens[-ENDING_WORDS:])


def _named(names: list[str], text: str) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text, re.IGNORECASE) for n in names)


def _characters(slug: str, states: list[MergedState], plan: str) -> list[MergedState]:
    states = [s for s in states if s.type == "character"]
    names = {e.id: [e.name, *e.aliases] for e in bible.visible_entities(slug, "character")}
    named = [s for s in states if _named(names.get(s.entity_id, [s.name]), plan)]
    return (named or states)[:MAX_CHARACTERS]


def build(slug: str, number: int) -> Briefing:
    chapter = chapters.get_chapter(slug, number)
    earlier = [c for c in chapters.list_chapters(slug) if c.number < number]
    previous = None
    if earlier:
        last = earlier[-1]
        previous = PreviousChapter(
            number=last.number,
            title=last.title,
            summary=last.summary.strip(),
            ending=_ending(chapters.current_content(slug, last.number)),
        )
    threads = [
        DueThread(id=t.id, title=t.title, status=t.status, due=due)
        for t in outline.list_threads(slug)
        if not t.proposed
        and t.status != "resolved"
        and (due := _due(t.planned_resolve_chapter, number))
    ]
    setups = [
        DueSetup(
            id=s.id,
            description=s.description,
            payoff=s.payoff,
            planted_chapter=s.planted_chapter,
            due=due,
        )
        for s in outline.list_setups(slug)
        if not s.proposed and s.status == "planted" and (due := _due(s.payoff_chapter, number))
    ]
    plan = "\n".join((chapter.title, chapter.brief, chapter.beats))
    # The state at the start of this chapter: as the previous chapter left it
    as_of = timeline.state_as_of(slug, number - 1)
    events = [e for e in activity.for_project(slug, ACTIVITY_WINDOW) if e.chapter == number]
    return Briefing(
        chapter=number,
        previous=previous,
        time_anchor=as_of.time_anchor,
        threads=threads,
        setups=setups,
        characters=_characters(slug, as_of.states, plan),
        activity=events[:MAX_ACTIVITY],
    )
