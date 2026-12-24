"""Tracking after approval: Claude proposes thread developments, setups and payoffs."""

from typing import Literal

from pydantic import BaseModel

from app.chapters import store as chapters
from app.costs import tracker
from app.errors import conflict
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


def _forget_tracking(slug: str, number: int) -> None:
    """Removes what an earlier tracking of this chapter added (chapter re-approved)."""
    for thread in store.list_threads(slug):
        auto_here = [e for e in thread.events if e.auto and e.chapter == number]
        if not auto_here:
            continue
        opened_here = thread.events[0].chapter == number and thread.events[0].auto
        if thread.proposed and opened_here:
            store.delete_thread(slug, thread.id)
            continue
        rest = [e for e in thread.events if not (e.auto and e.chapter == number)]
        store.update_thread(
            slug, thread.id, ThreadUpdate(events=rest, status=trim.status_with(thread, rest))
        )
    for setup in store.list_setups(slug):
        if setup.proposed and setup.planted_chapter == number:
            store.delete_setup(slug, setup.id)


def _without_tracking(threads: list[PlotThread], number: int) -> list[PlotThread]:
    """The threads as `_forget_tracking` will leave them, for a prompt built before it runs
    (the approval's shared call, generation/approval.py)."""
    kept = []
    for thread in threads:
        if not any(e.auto and e.chapter == number for e in thread.events):
            kept.append(thread)
        elif not (thread.proposed and thread.events[0].chapter == number and thread.events[0].auto):
            rest = [e for e in thread.events if not (e.auto and e.chapter == number)]
            changes = {"events": rest, "status": trim.status_with(thread, rest)}
            kept.append(thread.model_copy(update=changes))
    return kept


def _open_setups(slug: str, number: int) -> list[Setup]:
    return [
        s
        for s in store.list_setups(slug)
        if s.status == "planted" and (s.planted_chapter or 0) < number
    ]


def _tracking_prompt(slug: str, number: int) -> approval.Prompt | None:
    """Tracking share of the call: outline, known threads and open setups, then the task."""
    project = projects.get_project(slug)
    if project.translation_of:
        return None
    t = T[project.language]
    threads = _without_tracking(store.list_threads(slug), number)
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
            "\n".join(setup_line(s, t, with_id=True) for s in _open_setups(slug, number))
            or t["none"],
        )
    )
    return approval.Prompt(t["track_system"], parts, t["track_task"].format(number=number))


approval.register(approval.ApprovalPart("tracking", _Tracking, _tracking_prompt))


def track_chapter(slug: str, number: int, answer: _Tracking | None = None) -> TrackResult:
    """After approval: Claude suggests thread developments, new threads and setups
    and payoffs of open setups. New items are proposals the author confirms. `answer`: the
    approval call's answer (generation/approval.py), else Claude is asked here."""
    project = projects.get_project(slug)
    require_original(project)
    variants.require_open(slug, number)
    chapter = chapters.get_chapter(slug, number)
    if chapter.status != "approved":
        raise conflict("chapter.not_approved", number=number)
    if answer is None:
        part = _tracking_prompt(slug, number)
        assert part is not None
        heading = f"{number}. {chapter.title}" if chapter.title else str(number)
        text = f"## {heading}\n\n{chapters.current_content(slug, number)}"
        answer = complete_model(
            _Tracking,
            profile="outline_tracking",
            system=part.system,
            prompt="\n\n".join([*part.context, text, part.task]),
            max_tokens=TRACK_MAX_TOKENS,
            # Booked to the approval or the request, as before (not to the profile).
            action=tracker.current().action,
        )
    _forget_tracking(slug, number)
    outline_total = len(store.get_outline(slug).entries)
    threads = store.list_threads(slug)
    return _apply_tracking(slug, number, answer, threads, _open_setups(slug, number), outline_total)


def _apply_tracking(
    slug: str,
    number: int,
    result: _Tracking,
    threads: list[PlotThread],
    open_setups: list[Setup],
    outline_total: int,
) -> TrackResult:
    summary = TrackResult(chapter=number)
    by_id = {th.id: th for th in threads}
    changed: dict[int, PlotThread] = {}
    for raw in result.thread_events:
        thread = changed.get(raw.thread_id) or by_id.get(raw.thread_id)
        if thread is None:
            continue
        event = ThreadEvent(chapter=number, kind=raw.kind, note=raw.note, auto=True)
        status = max(thread.status, raw.kind, key=THREAD_ORDER.__getitem__)
        changed[thread.id] = store.update_thread(
            slug, thread.id, ThreadUpdate(events=[*thread.events, event], status=status)
        )
    summary.updated_threads = len(changed)

    known = {th.title.casefold() for th in threads}
    for raw in result.new_threads:
        title = raw.title.strip()[:200]
        if not title or title.casefold() in known:
            continue
        known.add(title.casefold())
        store.create_thread(
            slug,
            ThreadInput(
                title=title,
                description=raw.description,
                events=[ThreadEvent(chapter=number, kind="opened", note=raw.note, auto=True)],
                proposed=True,
            ),
        )
        summary.new_threads += 1

    for raw in result.new_setups:
        description = raw.description.strip()
        if not description:
            continue
        payoff_chapter = chapter_or_none(raw.payoff_chapter, outline_total or None)
        store.create_setup(
            slug,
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
        store.update_setup(slug, setup.id, SetupUpdate(status="paid_off", resolved_chapter=number))
        summary.paid_off += 1
    return summary


@on_chapter_approved
def track_safely(slug: str, number: int) -> None:
    """Background task after approval: errors must not affect the approval."""

    def task() -> None:
        if projects.get_project(slug).translation_of:
            return
        answer = approval.take(slug, number, "tracking")
        track_chapter(slug, number, answer if isinstance(answer, _Tracking) else None)

    run_safely(task, f"Tracking plot threads failed for chapter {number}")


@on_approved_chapter_deleted
def forget_deleted(slug: str, number: int) -> None:
    with store.connect(slug) as conn:
        trim.forget_chapter(conn, number)
