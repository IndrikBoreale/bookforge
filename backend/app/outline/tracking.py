"""Tracking after approval: Claude proposes thread developments, setups and payoffs."""

import sqlite3
from typing import Literal

from pydantic import BaseModel

from app.chapters import reading
from app.chapters import store as chapters
from app.costs import tracker
from app.generation import approval
from app.hooks import on_approved_chapter_deleted, on_chapter_approved
from app.llm.schema import strict_schema
from app.llm.tasks import run_safely
from app.llm.typed import complete_model
from app.outline import store, trim
from app.outline.models import (
    THREAD_ORDER,
    PlotThread,
    Setup,
    SetupInput,
    SetupUpdate,
    ThreadEvent,
    ThreadInput,
    ThreadUpdate,
    TrackResult,
)
from app.outline.prompts import T
from app.outline.sections import (
    chapter_or_none,
    entry_text,
    require_original,
    section,
    setup_line,
    thread_lines,
)
from app.projects import store as projects
from app.table import Target
from app.variants import guards as variants

# --- Tracking after approval ---------------------------------------------------------


class _ThreadEvent(BaseModel):
    thread_id: int
    kind: Literal["developed", "resolved"]
    note: str


class _NewThread(BaseModel):
    title: str
    description: str
    note: str


class _NewSetup(BaseModel):
    description: str
    payoff: str
    payoff_chapter: int = 0


class _Payoff(BaseModel):
    setup_id: int
    note: str


class _Tracking(BaseModel):
    thread_events: list[_ThreadEvent]
    new_threads: list[_NewThread]
    new_setups: list[_NewSetup]
    payoffs: list[_Payoff]


TRACK_SCHEMA = strict_schema(_Tracking)
# Short notes on threads and setups of one chapter (not the 16000 API default)
TRACK_MAX_TOKENS = 8000


# The prompt is built before `trim.forget_tracking` runs, which happens only once the answer is
# there. Both functions therefore show the plot as that will leave it.


def _known_threads(slug: str, number: int) -> list[PlotThread]:
    found = (trim.untracked(thread, number) for thread in store.list_threads(slug))
    return [thread for thread in found if thread is not None]


def _open_setups(target: Target, number: int) -> list[Setup]:
    """Open setups planted before the chapter, and all that will be open again."""

    def is_open(setup: Setup) -> bool:
        if setup.status == "paid_off" and setup.resolved_chapter == number:
            return setup.planted_chapter != number or not trim.replaced(setup, number)
        return setup.status == "planted" and (setup.planted_chapter or 0) < number

    return [s for s in store.list_setups(target) if is_open(s)]


def _known_setups(target: Target, number: int) -> list[Setup]:
    """Setups planted in the chapter that stay: the text must not propose them again."""
    planted = [s for s in store.list_setups(target) if s.planted_chapter == number]
    return [s for s in planted if not trim.replaced(s, number)]


def _tracking_prompt(slug: str, number: int) -> approval.Prompt | None:
    """Tracking share of the call: outline, known threads and open setups, then the task."""
    project = projects.get_project(slug)
    if project.translation_of:
        return None
    t = T[project.language]
    threads, open_setups = _known_threads(slug, number), _open_setups(slug, number)
    parts = []
    entry = store.get_entry(slug, number)
    outline = store.get_outline(slug)
    if outline.entries:
        parts.append(
            section(
                t["outline"],
                "\n".join(
                    f"- {e.number}" + (f". {e.title}" if e.title else "") + f": {e.goal}"
                    for e in outline.entries
                ),
            )
        )
    if entry:
        parts.append(section(f"{t['outline']}: {number}", entry_text(entry, t)))
    parts.append(section(t["known_threads"], thread_lines(threads, t, with_ids=True) or t["none"]))
    parts.append(
        section(
            t["known_setups"],
            "\n".join(setup_line(s, t, with_id=True) for s in open_setups) or t["none"],
        )
    )
    listed = {s.id for s in open_setups}
    if known := [s for s in _known_setups(slug, number) if s.id not in listed]:
        parts.append(section(t["chapter_setups"], "\n".join(setup_line(s, t) for s in known)))
    return approval.Prompt(t["track_system"], parts, t["track_task"].format(number=number))


approval.register(approval.ApprovalPart("tracking", _Tracking, _tracking_prompt))


def track_chapter(slug: str, number: int, *, after_approval: bool = False) -> TrackResult:
    """After approval: Claude suggests thread developments, new threads and setups
    and payoffs of open setups. New items are proposals the author confirms. `after_approval`:
    takes the approval call's answer (generation/approval.py) if one waits, else Claude is
    asked here."""
    project = projects.get_project(slug)
    require_original(project)
    variants.require_open(slug, number)
    text = reading.read(slug, number)
    answer = approval.take(slug, number, "tracking") if after_approval else None
    if not isinstance(answer, _Tracking):
        part = _tracking_prompt(slug, number)
        assert part is not None
        title = chapters.get_chapter(slug, number).title
        heading = f"{number}. {title}" if title else str(number)
        answer = complete_model(
            _Tracking,
            profile="outline_tracking",
            system=part.system,
            prompt="\n\n".join([*part.context, f"## {heading}\n\n{text.content}", part.task]),
            max_tokens=TRACK_MAX_TOKENS,
            # Booked to the approval or the request, as before (not to the profile).
            action=tracker.current().action,
        )
    outline_total = len(store.get_outline(slug).entries)
    with reading.storing(slug, text) as conn:
        open_setups = _open_setups(conn, number)
        trim.forget_tracking(conn, number)
        return _apply_tracking(conn, number, answer, open_setups, outline_total)


def _can_open(thread: PlotThread, number: int) -> bool:
    """Whether the text of this chapter may be the opening a known thread lacks, for example
    because the old text opened it. A planned proposal stays without: the opening would mark it
    as read from the text (`trim.untracked`)."""
    if thread.proposed and (not thread.events or thread.planned_open_chapter):
        return False
    return all(e.kind != "opened" and e.chapter >= number for e in thread.events)


def _apply_tracking(
    conn: sqlite3.Connection,
    number: int,
    result: _Tracking,
    open_setups: list[Setup],
    outline_total: int,
) -> TrackResult:
    summary = TrackResult(chapter=number)
    threads = store.list_threads(conn)
    by_id = {th.id: th for th in threads}
    changed: dict[int, PlotThread] = {}
    for raw in result.thread_events:
        thread = changed.get(raw.thread_id) or by_id.get(raw.thread_id)
        if thread is None:
            continue
        event = ThreadEvent(chapter=number, kind=raw.kind, note=raw.note, auto=True)
        status = max(thread.status, raw.kind, key=THREAD_ORDER.__getitem__)
        changed[thread.id] = store.update_thread(
            conn, thread.id, ThreadUpdate(events=[*thread.events, event], status=status)
        )

    known = {th.title.casefold(): th for th in threads}
    for raw in result.new_threads:
        title = raw.title.strip()[:200]
        if not title:
            continue
        opening = ThreadEvent(chapter=number, kind="opened", note=raw.note, auto=True)
        thread = known.get(title.casefold())
        if thread is None:
            data = ThreadInput(
                title=title, description=raw.description, events=[opening], proposed=True
            )
            known[title.casefold()] = store.create_thread(conn, data)
            summary.new_threads += 1
        elif _can_open(thread, number):
            events = [*changed.get(thread.id, thread).events, opening]
            changed[thread.id] = store.update_thread(conn, thread.id, ThreadUpdate(events=events))
    summary.updated_threads = len(changed)

    recorded = {s.description.casefold() for s in _known_setups(conn, number)}
    for raw in result.new_setups:
        description = raw.description.strip()
        if not description or description.casefold() in recorded:
            continue
        payoff_chapter = chapter_or_none(raw.payoff_chapter, outline_total or None)
        store.create_setup(
            conn,
            SetupInput(
                description=description,
                payoff=raw.payoff,
                planted_chapter=number,
                payoff_chapter=payoff_chapter
                if payoff_chapter and payoff_chapter > number
                else None,
                proposed=True,
            ),
            tracked=True,
        )
        summary.new_setups += 1

    setups = {s.id: s for s in open_setups}
    for raw in result.payoffs:
        setup = setups.pop(raw.setup_id, None)
        if setup is None:
            continue
        store.update_setup(conn, setup.id, SetupUpdate(status="paid_off", resolved_chapter=number))
        summary.paid_off += 1
    return summary


@on_chapter_approved
def track_safely(slug: str, number: int) -> None:
    """Background task after approval: errors must not affect the approval."""

    def task() -> None:
        if projects.get_project(slug).translation_of:
            return
        track_chapter(slug, number, after_approval=True)

    run_safely(task, f"Tracking plot threads failed for chapter {number}")


@on_approved_chapter_deleted
def forget_deleted(slug: str, number: int) -> None:
    with store.connect(slug) as conn:
        trim.forget_chapter(conn, number)
