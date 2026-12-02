"""More sources of passage fixes (M20 slice 4): open plot threads and setups (M11) and
character state conflicts (M12), stored as `chapter_issues` with their own `source`.

Threads and setups are synced after every whole-book review: one open issue per thread or
setup that is due (its planned chapter is written, or the whole outline is written), none for
those the author dismissed. They have no quote; `locate_plan.py` finds the insertion point.
State conflicts become an issue when the author asks for a fix in the state check.
"""

from app.chapters import issues
from app.chapters import store as chapters
from app.chapters.models import LogicIssue
from app.errors import bad_request
from app.outline import service as outline
from app.outline import store as plan
from app.outline.models import PlotThread, Setup
from app.projects import store as projects
from app.prompts import load_prompts
from app.timeline.models import StateConflict

T = load_prompts("autofix")
PLAN_SOURCES = ("thread", "setup")
CATEGORY = {"thread": "open_thread", "setup": "open_setup"}


def _written(slug: str) -> list[int]:
    return [
        c.number for c in chapters.list_chapters(slug) if chapters.current_content(slug, c.number)
    ]


def candidate_chapters(written: list[int], *numbers: int | None) -> list[int]:
    """The given chapters that are written, plus the last written chapter."""
    found = {n for n in numbers if n and n in written}
    if written:
        found.add(written[-1])
    return sorted(found)


def _thread_item(thread: PlotThread, written: list[int], t: dict) -> dict:
    explanation = t["thread_open"].format(title=thread.title, status=t["status"][thread.status])
    if thread.description:
        explanation += f" {thread.description}"
    notes = [f"{e.chapter}: {e.note}" for e in thread.events if e.note]
    if notes:
        explanation += f" ({'; '.join(notes)})"
    planned = thread.planned_resolve_chapter
    return {
        "chapters": candidate_chapters(written, planned, *(e.chapter for e in thread.events)),
        "explanation": explanation,
        "suggestion": t["thread_suggestion"].format(number=planned) if planned else "",
    }


def _setup_item(setup: Setup, written: list[int], t: dict) -> dict:
    explanation = t["setup_open"].format(
        description=setup.description, number=setup.planted_chapter or "?"
    )
    suggestion = t["setup_suggestion"].format(payoff=setup.payoff) if setup.payoff else ""
    if setup.payoff_chapter:
        suggestion = f"{suggestion} {t['setup_planned'].format(number=setup.payoff_chapter)}"
    return {
        "chapters": candidate_chapters(
            written, setup.payoff_chapter, setup.planted_chapter, setup.resolved_chapter
        ),
        "explanation": explanation,
        "suggestion": suggestion.strip(),
    }


def due_items(slug: str, lang: str) -> dict[str, dict[str, dict]]:
    """Issue texts of the due threads and setups, by source and fingerprint."""
    t = T[lang]
    written = _written(slug)
    if not written:
        return {source: {} for source in PLAN_SOURCES}
    status = outline.plan_status(slug)
    complete = not status.missing_chapters and bool(plan.get_outline(slug).entries)
    last = written[-1]
    threads = {
        f"thread:{th.id}": _thread_item(th, written, t)
        for th in status.open_threads
        if complete or (th.planned_resolve_chapter or last + 1) <= last
    }
    overdue = {s.id for s in status.overdue_setups}
    setups = {
        f"setup:{s.id}": _setup_item(s, written, t)
        for s in status.open_setups
        if complete or s.id in overdue
    }
    return {"thread": threads, "setup": setups}


def _awaiting_approval(slug: str) -> set[str]:
    """Fingerprints of issues fixed in a chapter that is not approved again yet. Tracking
    (M11) marks a thread resolved or a setup paid off only on approval, so until then the
    fixed issue must not come back as a new one."""
    approved = {c.number for c in chapters.list_chapters(slug) if c.status == "approved"}
    return {
        i.fingerprint
        for i in issues.list_issues(slug, "fixed")
        if i.source in PLAN_SOURCES and i.fixed_chapter and i.fixed_chapter not in approved
    }


def sync_plan(slug: str) -> None:
    """Open issues for the due threads and setups; those no longer due are removed."""
    project = projects.get_project(slug)
    if project.translation_of:
        return
    waiting = _awaiting_approval(slug)
    for source, items in due_items(slug, project.language).items():
        dismissed = issues.fingerprints(slug, source, "dismissed").keys() | waiting
        current = issues.fingerprints(slug, source, "open")
        issues.delete_open(slug, [i for fp, i in current.items() if fp not in items])
        for fp, item in items.items():
            if fp in dismissed:
                continue
            issues.add_issue(
                slug, source, item["chapters"], CATEGORY[source], "medium", "",
                item["explanation"], item["suggestion"], fp,
            )  # fmt: skip


def from_conflict(slug: str, number: int, conflict: StateConflict) -> LogicIssue:
    """The state conflict as an open issue of chapter `number` (reused if it already is one)."""
    project = projects.get_project(slug)
    if project.translation_of:
        raise bad_request("autofix.translation")
    chapters.get_chapter(slug, number)
    explanation = conflict.explanation.strip()
    if conflict.entity.strip():
        explanation = f"{conflict.entity.strip()}: {explanation}"
    fp = issues.fingerprint(conflict.category, [number], conflict.quote or explanation)
    return issues.add_issue(
        slug, "state", [number], conflict.category, conflict.severity, conflict.quote,
        explanation, conflict.suggestion, fp,
    )  # fmt: skip
