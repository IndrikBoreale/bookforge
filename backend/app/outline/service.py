"""Outline generation, generation context, tracking after approval, open-item status."""

import logging

from app.chapters import store as chapters
from app.errors import bad_request, conflict
from app.llm import client as llm
from app.outline import store
from app.outline.models import (
    THREAD_ORDER,
    DeriveResult,
    Outline,
    OutlineEntry,
    OutlineEntryInput,
    PlanStatus,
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
from app.projects import store as projects
from app.projects.models import Project
from app.script_review import service as script_review

log = logging.getLogger(__name__)

NEXT_ENTRIES = 2


def _section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}\n"


def _no_translation(project: Project) -> None:
    if project.translation_of:
        raise bad_request("outline.translation")


def _since(thread: PlotThread) -> str:
    if thread.events:
        return str(thread.events[0].chapter)
    return str(thread.planned_open_chapter or "?")


def _due_mark(planned: int | None, number: int | None, t: dict) -> str:
    if number is None or not planned:
        return ""
    if planned == number:
        return f" **{t['due']}**"
    if planned < number:
        return f" **{t['overdue']}**"
    return ""


def _entry_text(entry: OutlineEntry, t: dict) -> str:
    lines = []
    if entry.goal:
        lines.append(f"**{t['goal']}:** {entry.goal}")
    if entry.pov:
        lines.append(f"**{t['pov']}:** {entry.pov}")
    if entry.events:
        lines.append(f"**{t['events']}:**\n{entry.events}")
    if entry.notes.strip():
        lines.append(f"**{t['notes']}:** {entry.notes.strip()}")
    return "\n".join(lines)


def thread_lines(
    threads: list[PlotThread], t: dict, with_ids: bool = False, number: int | None = None
) -> str:
    """One line per thread. With a chapter number, planned resolutions are marked due."""
    lines = []
    for thread in threads:
        line = "- "
        if with_ids:
            line += f"[{thread.id}] "
        line += "**" + t["thread_line"].format(
            title=thread.title, status=t["status"][thread.status], since=_since(thread)
        )
        line += "**"
        if thread.proposed:
            line += f" ({t['proposal']})"
        if thread.description:
            line += f": {thread.description}"
        latest = next((e for e in reversed(thread.events) if e.note), None)
        if latest:
            label = t["last"]
            line += f" ({label}, {latest.chapter}: {latest.note})"
        plan = []
        if thread.planned_open_chapter and not thread.events:
            plan.append(t["open_planned"].format(number=thread.planned_open_chapter))
        if thread.planned_resolve_chapter:
            plan.append(t["resolve_planned"].format(number=thread.planned_resolve_chapter))
        if plan:
            line += f" ({'; '.join(plan)})"
        if thread.status != "resolved":
            line += _due_mark(thread.planned_resolve_chapter, number, t)
        lines.append(line)
    return "\n".join(lines)


def setup_line(setup: Setup, t: dict, number: int | None = None, with_id: bool = False) -> str:
    line = "- "
    if with_id:
        line += f"[{setup.id}] "
    line += setup.description
    if setup.payoff:
        line += f" → {t['setup_payoff']}: {setup.payoff}"
    info = []
    if setup.planted_chapter:
        info.append(t["planted"].format(number=setup.planted_chapter))
    if setup.payoff_chapter:
        info.append(t["payoff_planned"].format(number=setup.payoff_chapter))
    if info:
        line += f" ({'; '.join(info)})"
    if setup.proposed:
        line += f" ({t['proposal']})"
    line += _due_mark(setup.payoff_chapter, number, t)
    return line


def _opened_before(thread: PlotThread, number: int) -> bool:
    """Opened in the text before this chapter, or planned before it (or flexible)."""
    if thread.events:
        return thread.events[0].chapter < number
    return thread.planned_open_chapter is None or thread.planned_open_chapter < number


def context_section(project: Project, number: int) -> str:
    """Section for the chapter context (scene plan and draft): place in the outline,
    open threads and open setups. Empty if nothing is planned or tracked."""
    slug = project.slug
    t = T[project.language]
    outline = store.get_outline(slug)
    parts = []
    if outline.entries:
        total = len(outline.entries)
        entry = next((e for e in outline.entries if e.number == number), None)
        if entry is None:
            parts.append(
                _section(t["outline"], t["not_planned"].format(number=number, total=total))
            )
        else:
            body = [t["position"].format(number=number, total=total)]
            if entry.title:
                body.append(f"**{entry.title}**")
            body.append(_entry_text(entry, t))
            upcoming = [e for e in outline.entries if number < e.number <= number + NEXT_ENTRIES]
            if upcoming:
                body.append(
                    f"### {t['next']}\n\n"
                    + "\n".join(
                        f"- {e.number}"
                        + (f". {e.title}" if e.title else "")
                        + (f": {e.goal}" if e.goal else "")
                        for e in upcoming
                    )
                )
            body.append(t["follow"])
            parts.append(_section(t["outline"], "\n\n".join(b for b in body if b)))

    unresolved = [th for th in store.list_threads(slug) if th.status != "resolved"]
    threads = [th for th in unresolved if _opened_before(th, number)]
    to_open = [th for th in unresolved if not th.events and th.planned_open_chapter == number]
    if threads:
        parts.append(_section(t["threads"], thread_lines(threads, t, number=number)))
    if to_open:
        parts.append(_section(t["to_open"], thread_lines(to_open, t)))
    setups = [s for s in store.list_setups(slug) if s.status == "planted"]
    open_setups = [s for s in setups if s.planted_chapter is None or s.planted_chapter < number]
    to_plant = [s for s in setups if s.planted_chapter == number]
    if open_setups:
        parts.append(
            _section(t["setups"], "\n".join(setup_line(s, t, number) for s in open_setups))
        )
    if to_plant:
        parts.append(_section(t["to_plant"], "\n".join(setup_line(s, t) for s in to_plant)))
    if threads or open_setups:
        parts.append(t["threads_hint"])
    return "\n\n".join(parts)


# --- Outline generation ------------------------------------------------------------

OUTLINE_SCHEMA = {
    "type": "object",
    "properties": {
        "chapters": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "goal": {"type": "string"},
                    "events": {"type": "string"},
                    "pov": {"type": "string"},
                },
                "required": ["title", "goal", "events", "pov"],
                "additionalProperties": False,
            },
        },
        "threads": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "opened_chapter": {"type": "integer"},
                    "resolved_chapter": {"type": "integer"},
                },
                "required": ["title", "description", "opened_chapter", "resolved_chapter"],
                "additionalProperties": False,
            },
        },
        "setups": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "description": {"type": "string"},
                    "payoff": {"type": "string"},
                    "planted_chapter": {"type": "integer"},
                    "payoff_chapter": {"type": "integer"},
                },
                "required": ["description", "payoff", "planted_chapter", "payoff_chapter"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["chapters", "threads", "setups"],
    "additionalProperties": False,
}

# Threads and setups only (derived from the script without touching the outline).
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "threads": OUTLINE_SCHEMA["properties"]["threads"],
        "setups": OUTLINE_SCHEMA["properties"]["setups"],
    },
    "required": ["threads", "setups"],
    "additionalProperties": False,
}


def _chapter_or_none(value, limit: int | None) -> int | None:
    """Valid chapter number or None (0 and out-of-range values mean "unknown")."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if number < 1 or (limit is not None and number > limit):
        return None
    return number


def _ordered(start: int | None, end: int | None) -> tuple[int | None, int | None]:
    """A planned end before the start is dropped (flexible) instead of rejected."""
    if start and end and end < start:
        return start, None
    return start, end


def script_basis(slug: str, t: dict) -> str:
    """Summary, plot points, timeline and open questions from the script analysis.
    Empty without a current analysis."""
    review = script_review.get_review(slug)
    if review.status != "ready" or review.analysis is None:
        return ""
    extraction = review.analysis.extraction
    blocks = [extraction.summary.strip()] if extraction.summary.strip() else []
    for key, items in (
        ("plot_points", extraction.plot_points),
        ("timeline", extraction.timeline),
        ("open_questions", extraction.open_questions),
    ):
        if items:
            blocks.append(f"### {t[key]}\n\n" + "\n".join(f"- {i}" for i in items))
    return _section(t["script_basis"], "\n\n".join(blocks)) if blocks else ""


def _written_section(written: list, t: dict) -> str:
    return _section(
        t["written"],
        "\n\n".join(
            f"### {c.number}. {c.title}".rstrip(". ") + f"\n\n{c.summary.strip()}" for c in written
        ),
    )


def _outline_section(outline: Outline, t: dict) -> str:
    return _section(
        t["current_outline"],
        "\n\n".join(
            f"### {e.number}. {e.title}".rstrip(". ") + f"\n\n{_entry_text(e, t)}"
            for e in outline.entries
        ),
    )


def generate_outline(
    slug: str, target_chapters: int | None = None, instructions: str = ""
) -> Outline:
    """Claude proposes the whole-book outline from script, Bible, genre and target length.
    Planned threads and setups are added as proposals for the author to confirm."""
    from app.generation import context  # Late import: context imports this module

    project = projects.get_project(slug)
    _no_translation(project)
    # The outline is built from the script: same gate as scene plans and drafts.
    script_review.require_ready(slug)
    t = T[project.language]
    current = store.get_outline(slug)
    written = [c for c in chapters.list_chapters(slug) if c.status == "approved"]
    parts = []
    basis = script_basis(slug, t)
    if basis:
        parts.append(basis)
    if written:
        parts.append(_written_section(written, t))
    if current.entries:
        parts.append(_outline_section(current, t))
    if instructions.strip():
        parts.append(_section(t["author_wishes"], instructions))
    count = t["count_fixed"].format(n=target_chapters) if target_chapters else t["count_free"]
    parts.append(t["outline_task"].format(count=count, words=project.style.chapter_words))

    # Same system prompt as the chapter pipeline (style, genre, script, Bible): cached.
    result = llm.complete_json(
        system=context.system_prompt(project) + "\n\n" + t["outline_system"],
        prompt="\n\n".join(parts),
        schema=OUTLINE_SCHEMA,
        effort="high",
    )
    raw_chapters = result.get("chapters") or []
    if not raw_chapters:
        raise conflict("outline.empty")
    entries = [
        OutlineEntryInput(
            title=str(c.get("title", ""))[:200],
            goal=str(c.get("goal", "")),
            events=str(c.get("events", "")),
            pov=str(c.get("pov", ""))[:200],
        )
        for c in raw_chapters
    ]
    # Written chapters keep their real titles.
    for chapter in written:
        if chapter.number <= len(entries) and chapter.title:
            entries[chapter.number - 1].title = chapter.title
    last_written = written[-1].number if written else 0
    stale = _planned_proposals(slug, last_written)
    outline = store.save_outline(slug, entries, target_chapters, generated=True)
    _replace_planned_proposals(slug, stale, result, len(entries), last_written)
    return outline


def derive_plan(slug: str, instructions: str = "") -> DeriveResult:
    """Claude derives plot threads and setups from the script and assigns them to the
    outline's chapters (0 = flexible). The outline itself stays unchanged. New items are
    proposals; unconfirmed planning proposals from an earlier run are replaced."""
    from app.generation import context  # Late import: context imports this module

    project = projects.get_project(slug)
    _no_translation(project)
    if script_review.get_review(slug).status == "no_script":
        raise conflict("outline.no_script")
    script_review.require_ready(slug)
    t = T[project.language]
    outline = store.get_outline(slug)
    written = [c for c in chapters.list_chapters(slug) if c.status == "approved"]
    last_written = written[-1].number if written else 0
    stale = _planned_proposals(slug, last_written)
    stale_threads = {th.id for th in stale[0]}
    stale_setups = {s.id for s in stale[1]}
    kept_threads = [th for th in store.list_threads(slug) if th.id not in stale_threads]
    kept_setups = [s for s in store.list_setups(slug) if s.id not in stale_setups]

    parts = []
    basis = script_basis(slug, t)
    if basis:
        parts.append(basis)
    if written:
        parts.append(_written_section(written, t))
    if outline.entries:
        parts.append(_outline_section(outline, t))
    if kept_threads or kept_setups:
        known = [thread_lines(kept_threads, t)] if kept_threads else []
        known += [setup_line(s, t) for s in kept_setups]
        parts.append(_section(t["known_plan"], "\n".join(known)))
    if instructions.strip():
        parts.append(_section(t["author_wishes"], instructions))
    parts.append(t["derive_task"])
    # Same system prompt as the chapter pipeline (style, genre, script, Bible): cached.
    result = llm.complete_json(
        system=context.system_prompt(project) + "\n\n" + t["derive_system"],
        prompt="\n\n".join(parts),
        schema=PLAN_SCHEMA,
        effort="high",
    )
    total = len(outline.entries) or None
    return _replace_planned_proposals(slug, stale, result, total, last_written)


def _planned_proposals(slug: str, last_written: int) -> tuple[list[PlotThread], list[Setup]]:
    """Unconfirmed planning proposals that a new planning run replaces. Setups proposed
    by the tracking always carry their (written) chapter, so flexible ones are planned."""
    threads = [th for th in store.list_threads(slug) if th.proposed and not th.events]
    setups = [
        s
        for s in store.list_setups(slug)
        if s.proposed and (s.planted_chapter is None or s.planted_chapter > last_written)
    ]
    return threads, setups


def _replace_planned_proposals(
    slug: str,
    stale: tuple[list[PlotThread], list[Setup]],
    result: dict,
    total: int | None,
    last_written: int,
) -> DeriveResult:
    """Unconfirmed planning proposals from an earlier run are replaced by new ones."""
    for thread in stale[0]:
        store.delete_thread(slug, thread.id)
    for setup in stale[1]:
        store.delete_setup(slug, setup.id)

    summary = DeriveResult()
    known = {th.title.casefold() for th in store.list_threads(slug)}
    for raw in result.get("threads") or []:
        title = str(raw.get("title", "")).strip()[:200]
        if not title or title.casefold() in known:
            continue
        known.add(title.casefold())
        opened, resolved = _ordered(
            _chapter_or_none(raw.get("opened_chapter"), total),
            _chapter_or_none(raw.get("resolved_chapter"), total),
        )
        store.create_thread(
            slug,
            ThreadInput(
                title=title,
                description=str(raw.get("description", "")),
                planned_open_chapter=opened,
                planned_resolve_chapter=resolved,
                proposed=True,
            ),
        )
        summary.new_threads += 1
    known_setups = {s.description.casefold() for s in store.list_setups(slug)}
    for raw in result.get("setups") or []:
        description = str(raw.get("description", "")).strip()
        planted, payoff = _ordered(
            _chapter_or_none(raw.get("planted_chapter"), total),
            _chapter_or_none(raw.get("payoff_chapter"), total),
        )
        if not description or description.casefold() in known_setups:
            continue
        if planted is not None and planted <= last_written:
            continue  # Already written chapters are tracked from their text instead
        known_setups.add(description.casefold())
        store.create_setup(
            slug,
            SetupInput(
                description=description,
                payoff=str(raw.get("payoff", "")),
                planted_chapter=planted,
                payoff_chapter=payoff,
                proposed=True,
            ),
        )
        summary.new_setups += 1
    return summary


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
    _no_translation(project)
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
            _section(
                t["outline"],
                "\n".join(
                    f"- {e.number}" + (f". {e.title}" if e.title else "") + f": {e.goal}"
                    for e in outline.entries
                ),
            )
        )
    if entry:
        parts.append(_section(f"{t['outline']}: {number}", _entry_text(entry, t)))
    parts.append(_section(t["known_threads"], thread_lines(threads, t, with_ids=True) or t["none"]))
    parts.append(
        _section(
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
        payoff_chapter = _chapter_or_none(raw.get("payoff_chapter"), outline_total or None)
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


def track_safely(slug: str, number: int) -> None:
    """Background task after approval: errors must not affect the approval."""
    try:
        if projects.get_project(slug).translation_of:
            return
        track_chapter(slug, number)
    except Exception:
        log.exception("Tracking plot threads failed for chapter %s", number)


# --- Open items (review and export) ----------------------------------------------------


def plan_status(slug: str) -> PlanStatus:
    written = [
        c.number for c in chapters.list_chapters(slug) if chapters.current_content(slug, c.number)
    ]
    last = max(written, default=0)
    outline = store.get_outline(slug)
    open_threads = [
        th for th in store.list_threads(slug) if not th.proposed and th.status != "resolved"
    ]
    open_setups = [
        s
        for s in store.list_setups(slug)
        if not s.proposed and s.status == "planted" and (s.planted_chapter or 0) <= last
    ]
    overdue = [s for s in open_setups if s.payoff_chapter and s.payoff_chapter <= last]
    missing = [e.number for e in outline.entries if e.number not in written]
    return PlanStatus(
        open_threads=open_threads,
        open_setups=open_setups,
        overdue_setups=overdue,
        missing_chapters=missing,
    )


def review_section(slug: str, lang: str) -> str:
    """Tracked threads and setups as extra input for the whole-book continuity review."""
    t = T[lang]
    threads = [th for th in store.list_threads(slug) if not th.proposed]
    setups = [s for s in store.list_setups(slug) if not s.proposed and s.status == "planted"]
    if not threads and not setups:
        return ""
    lines = []
    if threads:
        lines.append(thread_lines(threads, t))
    if setups:
        lines.append("\n".join(setup_line(s, t) for s in setups))
    return _section(t["review_plan"], "\n".join(lines))
