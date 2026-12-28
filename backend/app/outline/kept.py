"""Threads and setups that stay when the outline is generated again: Claude knows them, so it
does not propose them twice, and gives those the author has not confirmed a new planned end."""

from pydantic import BaseModel

from app.outline import store
from app.outline.models import PlotThread, Setup, SetupUpdate, ThreadUpdate
from app.outline.sections import chapter_or_none, section, setup_line, thread_lines


class _KeptThread(BaseModel):
    id: int
    resolved_chapter: int = 0


class _KeptSetup(BaseModel):
    id: int
    payoff_chapter: int = 0


class NewEnds(BaseModel):
    """Part of the answer to an outline call that shows open proposals."""

    kept_threads: list[_KeptThread] = []
    kept_setups: list[_KeptSetup] = []


def _movable_threads(threads: list[PlotThread]) -> list[PlotThread]:
    return [th for th in threads if th.proposed and th.events and th.status != "resolved"]


def _movable_setups(setups: list[Setup], last_written: int) -> list[Setup]:
    return [
        s
        for s in setups
        if s.proposed and s.status == "planted" and s.planted_chapter in range(1, last_written + 1)
    ]


def prompt_parts(
    threads: list[PlotThread], setups: list[Setup], last_written: int, t: dict
) -> tuple[list[str], str]:
    """The sections with what stays, and what the task says about it. The second part asks for
    `NewEnds`; it is empty if the planned ends of all of it stay."""
    parts = []
    if threads:
        parts.append(section(t["known_threads"], thread_lines(threads, t, with_ids=True)))
    if setups:
        lines = "\n".join(setup_line(s, t, with_id=True) for s in setups)
        parts.append(section(t["kept_setups"], lines))
    if parts:
        parts.append(t["kept_task"])
    movable = _movable_threads(threads) or _movable_setups(setups, last_written)
    return parts, t["new_ends_task"] if movable else ""


def move_ends(slug: str, ends: NewEnds, total: int, last_written: int) -> None:
    """The planned ends in the new outline of `total` chapters. One Claude left out stays if the
    outline still has its chapter; one that is no unwritten chapter becomes flexible."""

    def valid(chapter: int | None, start: int | None) -> int | None:
        end = chapter_or_none(chapter, total)
        return end if end and end > last_written and end >= (start or 0) else None

    thread_ends = {k.id: k.resolved_chapter for k in ends.kept_threads}
    for th in _movable_threads(store.list_threads(slug)):
        planned = th.planned_resolve_chapter
        end = valid(thread_ends.get(th.id, planned), th.planned_open_chapter)
        if end != planned:
            store.update_thread(slug, th.id, ThreadUpdate(planned_resolve_chapter=end))
    setup_ends = {k.id: k.payoff_chapter for k in ends.kept_setups}
    for s in _movable_setups(store.list_setups(slug), last_written):
        end = valid(setup_ends.get(s.id, s.payoff_chapter), s.planted_chapter)
        if end != s.payoff_chapter:
            store.update_setup(slug, s.id, SetupUpdate(payoff_chapter=end))
