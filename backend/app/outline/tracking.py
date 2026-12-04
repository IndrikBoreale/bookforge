"""Tracking after approval: Claude proposes thread developments, setups and payoffs."""

from app.chapters import store as chapters
from app.errors import conflict
from app.hooks import on_chapter_approved
from app.llm import client as llm
from app.llm.tasks import run_safely
from app.outline import store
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

# --- Tracking after approval ---------------------------------------------------------

TRACK_SCHEMA = {
    "type": "object",
    "properties": {
        "thread_events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "thread_id": {"type": "integer"},
                    "kind": {"type": "string", "enum": ["developed", "resolved"]},
                    "note": {"type": "string"},
                },
                "required": ["thread_id", "kind", "note"],
                "additionalProperties": False,
            },
        },
        "new_threads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "note": {"type": "string"},
                },
                "required": ["title", "description", "note"],
                "additionalProperties": False,
            },
        },
        "new_setups": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "payoff": {"type": "string"},
                    "payoff_chapter": {"type": "integer"},
                },
                "required": ["description", "payoff", "payoff_chapter"],
                "additionalProperties": False,
            },
        },
        "payoffs": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"setup_id": {"type": "integer"}, "note": {"type": "string"}},
                "required": ["setup_id", "note"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["thread_events", "new_threads", "new_setups", "payoffs"],
    "additionalProperties": False,
}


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
        store.update_thread(slug, thread.id, ThreadUpdate(events=rest))
    for setup in store.list_setups(slug):
        if setup.proposed and setup.planted_chapter == number:
            store.delete_setup(slug, setup.id)


def track_chapter(slug: str, number: int) -> TrackResult:
    """After approval: Claude suggests thread developments, new threads and setups
    and payoffs of open setups. New items are proposals the author confirms."""
    project = projects.get_project(slug)
    require_original(project)
    chapter = chapters.get_chapter(slug, number)
    if chapter.status != "approved":
        raise conflict("chapter.not_approved", number=number)
    t = T[project.language]
    _forget_tracking(slug, number)

    threads = store.list_threads(slug)
    open_setups = [
        s
        for s in store.list_setups(slug)
        if s.status == "planted" and (s.planted_chapter or 0) < number
    ]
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
    heading = f"{number}. {chapter.title}" if chapter.title else str(number)
    parts.append(f"## {heading}\n\n{chapters.current_content(slug, number)}")
    parts.append(t["track_task"].format(number=number))
    result = llm.complete_json(
        system=t["track_system"], prompt="\n\n".join(parts), schema=TRACK_SCHEMA, effort="low"
    )
    return _apply_tracking(slug, number, result, threads, open_setups, len(outline.entries))


def _apply_tracking(
    slug: str,
    number: int,
    result: dict,
    threads: list[PlotThread],
    open_setups: list[Setup],
    outline_total: int,
) -> TrackResult:
    summary = TrackResult(chapter=number)
    by_id = {th.id: th for th in threads}
    changed: dict[int, PlotThread] = {}
    for raw in result.get("thread_events") or []:
        thread = changed.get(raw.get("thread_id")) or by_id.get(raw.get("thread_id"))
        kind = raw.get("kind")
        if thread is None or kind not in ("developed", "resolved"):
            continue
        event = ThreadEvent(chapter=number, kind=kind, note=str(raw.get("note", "")), auto=True)
        status = max(thread.status, kind, key=THREAD_ORDER.__getitem__)
        changed[thread.id] = store.update_thread(
            slug, thread.id, ThreadUpdate(events=[*thread.events, event], status=status)
        )
    summary.updated_threads = len(changed)

    known = {th.title.casefold() for th in threads}
    for raw in result.get("new_threads") or []:
        title = str(raw.get("title", "")).strip()[:200]
        if not title or title.casefold() in known:
            continue
        known.add(title.casefold())
        store.create_thread(
            slug,
            ThreadInput(
                title=title,
                description=str(raw.get("description", "")),
                events=[
                    ThreadEvent(
                        chapter=number, kind="opened", note=str(raw.get("note", "")), auto=True
                    )
                ],
                proposed=True,
            ),
        )
        summary.new_threads += 1

    for raw in result.get("new_setups") or []:
        description = str(raw.get("description", "")).strip()
        if not description:
            continue
        payoff_chapter = chapter_or_none(raw.get("payoff_chapter"), outline_total or None)
        store.create_setup(
            slug,
            SetupInput(
                description=description,
                payoff=str(raw.get("payoff", "")),
                planted_chapter=number,
                payoff_chapter=payoff_chapter
                if payoff_chapter and payoff_chapter > number
                else None,
                proposed=True,
            ),
        )
        summary.new_setups += 1

    setups = {s.id: s for s in open_setups}
    for raw in result.get("payoffs") or []:
        setup = setups.pop(raw.get("setup_id"), None)
        if setup is None:
            continue
        store.update_setup(slug, setup.id, SetupUpdate(status="paid_off", resolved_chapter=number))
        summary.paid_off += 1
    return summary


@on_chapter_approved
def track_safely(slug: str, number: int) -> None:
    """Background task after approval: errors must not affect the approval."""

    def task() -> None:
        if not projects.get_project(slug).translation_of:
            track_chapter(slug, number)

    run_safely(task, f"Tracking plot threads failed for chapter {number}")
