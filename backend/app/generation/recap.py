"""Rolling "story so far" recap: caps the earlier-chapters part of every chapter prompt.

A chapter prompt carries the summaries of the last `recent_chapters` chapters in full. Older
chapters go in as one recap that a cheap model condenses every `recap_every` chapters, so
the prompt stops growing with the book and the recap part changes only at those
boundaries (project setting `context`, `ContextBudget`).

Recaps are stored per boundary (`story_recaps.through`, a multiple of `recap_every`), each
with a fingerprint of the summaries it covers. A changed earlier summary makes it stale: the
context then sends those summaries in full until the next approval condenses again, so a
prompt never carries an outdated recap and building a context never calls Claude."""

import hashlib
import logging

from app.chapters import store as chapters
from app.chapters.models import Chapter
from app.clock import now_iso
from app.costs.context import usage_context
from app.errors import AppError
from app.generation.prompts import T
from app.hooks import on_chapter_approved, on_chapter_deleted
from app.llm import client as llm
from app.llm import profiles
from app.projects import store as projects
from app.projects.db import connect
from app.projects.models import Project

log = logging.getLogger(__name__)
# About 900 words; thinking counts towards the ceiling too
MAX_TOKENS = 6000


def boundary(project: Project, number: int) -> int:
    """The last chapter the recap covers for a prompt of chapter `number` (0: none)."""
    budget = project.context
    older = number - 1 - budget.recent_chapters
    return max(0, older // budget.recap_every * budget.recap_every)


def earlier_text(chapter: Chapter, t: dict) -> str:
    """Summary of an accepted chapter. Chapters planned ahead but not written yet
    contribute their plan, so scene plans for later chapters build on it."""
    if chapter.summary.strip():
        return chapter.summary.strip()
    plan = "\n\n".join(p for p in (chapter.brief.strip(), chapter.beats.strip()) if p)
    return f"({t['planned_only']})\n\n{plan}" if plan else f"({t['planned_only']})"


def summary_block(chapter: Chapter, t: dict) -> str:
    title = f": {chapter.title}" if chapter.title else ""
    heading = t["chapter"].format(number=chapter.number)
    return f"### {heading}{title}\n\n{earlier_text(chapter, t)}"


def _fingerprint(covered: list[Chapter], t: dict) -> str:
    text = "\n\n".join(summary_block(c, t) for c in covered)
    return hashlib.sha256(text.encode()).hexdigest()


def _stored(slug: str, through: int) -> tuple[str, str] | None:
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT fingerprint, text FROM story_recaps WHERE through = ?", (through,)
        ).fetchone()
    return None if row is None else (row["fingerprint"], row["text"])


def current(project: Project, number: int, earlier: list[Chapter]) -> tuple[str, int]:
    """The valid recap for a prompt of chapter `number` and the last chapter it covers;
    ("", 0) when there is none yet or it is stale."""
    through = boundary(project, number)
    if not through:
        return "", 0
    t = T[project.language]
    stored = _stored(project.slug, through)
    covered = [c for c in earlier if c.number <= through]
    if stored is None or stored[0] != _fingerprint(covered, t):
        return "", 0
    return stored[1], through


def _condense(project: Project, previous: str, new: list[Chapter], through: int) -> str:
    t = T[project.language]
    parts = []
    if previous:
        parts.append(f"## {t['story_so_far'].format(last=through - len(new))}\n\n{previous}")
    parts.append(f"## {t['summaries']}\n\n" + "\n\n".join(summary_block(c, t) for c in new))
    parts.append(t["recap_task"].format(last=through))
    with usage_context(action="story_recap"):
        text = llm.complete(
            system=t["recap_system"],
            prompt="\n\n".join(parts),
            max_tokens=MAX_TOKENS,
            **profiles.kwargs("story_recap"),
        )
    text = text.strip()
    if not text:  # Stored, it would take the place of the summaries it covers
        raise AppError(502, "llm.empty")
    return text


def refresh(slug: str, number: int) -> int:
    """Condense every boundary the prompt of chapter `number` needs that is missing or
    stale, each from the one before plus the next `recap_every` summaries. Returns the
    number of Claude calls made."""
    project = projects.get_project(slug)
    target = boundary(project, number)
    every = project.context.recap_every
    t = T[project.language]
    earlier = [c for c in chapters.list_chapters(slug) if c.number < number]
    previous, calls = "", 0
    for through in range(every, target + 1, every):
        covered = [c for c in earlier if c.number <= through]
        fingerprint = _fingerprint(covered, t)
        stored = _stored(slug, through)
        if stored is not None and stored[0] == fingerprint:
            previous = stored[1]
            continue
        new = [c for c in covered if c.number > through - every]
        previous = _condense(project, previous, new, through)
        calls += 1
        with connect(slug) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO story_recaps (through, fingerprint, text, created_at)"
                " VALUES (?, ?, ?, ?)",
                (through, fingerprint, previous, now_iso()),
            )
    return calls


@on_chapter_approved
def refresh_after_approval(slug: str, number: int) -> None:
    """After an approval, prepare the recap the next chapter's prompts need."""
    project = projects.get_project(slug)
    if project.translation_of:
        return
    approved = [c.number for c in chapters.list_chapters(slug) if c.status == "approved"]
    refresh(slug, max([number, *approved]) + 1)


@on_chapter_deleted
def delete_for_chapter(slug: str, number: int) -> None:
    """Every recap that covers the chapter: its own boundary and the later ones."""
    with connect(slug) as conn:
        conn.execute("DELETE FROM story_recaps WHERE through >= ?", (number,))
