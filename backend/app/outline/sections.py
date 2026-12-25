"""Outline, plot threads and setups as Markdown sections for Claude prompts."""

from app.outline import store
from app.outline.models import (
    OutlineEntry,
    PlotThread,
    Setup,
)
from app.outline.prompts import T
from app.projects import store as projects
from app.projects.models import Project

NEXT_ENTRIES = 2


def section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}\n"


def require_original(project: Project) -> None:
    projects.require_original(project, "outline.translation")


def can_open(thread: PlotThread, number: int) -> bool:
    """Whether the text of this chapter may be the opening the thread lacks: it is planned, or
    an earlier text of the chapter opened it."""
    return all(e.kind != "opened" and e.chapter >= number for e in thread.events)


def _title(thread: PlotThread, t: dict, number: int | None) -> str:
    """The thread with its status and since when. Where the text of chapter `number` can open it
    (`can_open`), it is not opened yet, unless that was planned for an earlier chapter."""
    status = t["status"][thread.status]
    planned = thread.planned_open_chapter
    waits = number is not None and can_open(thread, number) and (planned or number) >= number
    if thread.events:
        line, since = t["thread_later" if waits else "thread_line"], thread.events[0].chapter
        return line.format(title=thread.title, status=status, since=since)
    if planned and not waits:
        return t["thread_line"].format(title=thread.title, status=status, since=planned)
    if thread.status == "opened":
        status = t["not_opened"]
    return t["thread_unopened"].format(title=thread.title, status=status)


def _due_mark(planned: int | None, number: int | None, t: dict) -> str:
    if number is None or not planned:
        return ""
    if planned == number:
        return f" **{t['due']}**"
    if planned < number:
        return f" **{t['overdue']}**"
    return ""


def entry_text(entry: OutlineEntry, t: dict) -> str:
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
    threads: list[PlotThread],
    t: dict,
    with_ids: bool = False,
    number: int | None = None,
    due: bool = False,
) -> str:
    """One line per thread, as the text of chapter `number` finds it. `due`: planned resolutions
    are marked due."""
    lines = []
    for thread in threads:
        line = "- "
        if with_ids:
            line += f"[{thread.id}] "
        line += f"**{_title(thread, t, number)}**"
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
        if due and thread.status != "resolved":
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
            parts.append(section(t["outline"], t["not_planned"].format(number=number, total=total)))
        else:
            body = [t["position"].format(number=number, total=total)]
            if entry.title:
                body.append(f"**{entry.title}**")
            body.append(entry_text(entry, t))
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
            parts.append(section(t["outline"], "\n\n".join(b for b in body if b)))

    unresolved = [th for th in store.list_threads(slug) if th.status != "resolved"]
    threads = [th for th in unresolved if _opened_before(th, number)]
    to_open = [th for th in unresolved if not th.events and th.planned_open_chapter == number]
    if threads:
        parts.append(section(t["threads"], thread_lines(threads, t, number=number, due=True)))
    if to_open:
        parts.append(section(t["to_open"], thread_lines(to_open, t, number=number)))
    setups = [s for s in store.list_setups(slug) if s.status == "planted"]
    open_setups = [s for s in setups if s.planted_chapter is None or s.planted_chapter < number]
    to_plant = [s for s in setups if s.planted_chapter == number]
    if open_setups:
        parts.append(section(t["setups"], "\n".join(setup_line(s, t, number) for s in open_setups)))
    if to_plant:
        parts.append(section(t["to_plant"], "\n".join(setup_line(s, t) for s in to_plant)))
    if threads or open_setups:
        parts.append(t["threads_hint"])
    return "\n\n".join(parts)


def chapter_or_none(value, limit: int | None) -> int | None:
    """Valid chapter number or None (0 and out-of-range values mean "unknown")."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    if number < 1 or (limit is not None and number > limit):
        return None
    return number
