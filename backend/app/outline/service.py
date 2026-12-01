"""Outline features in one place: open-item status and the review section live here;
generation (generate.py), prompt sections (sections.py) and tracking after approval
(tracking.py) are re-exported so callers keep importing app.outline.service."""

from app.chapters import store as chapters
from app.outline import store
from app.outline.generate import derive_plan, generate_outline
from app.outline.models import PlanStatus
from app.outline.prompts import T
from app.outline.sections import context_section, section, setup_line, thread_lines
from app.outline.tracking import track_chapter, track_safely

__all__ = [
    "context_section",
    "derive_plan",
    "generate_outline",
    "plan_status",
    "review_section",
    "setup_line",
    "thread_lines",
    "track_chapter",
    "track_safely",
]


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
    return section(t["review_plan"], "\n".join(lines))
