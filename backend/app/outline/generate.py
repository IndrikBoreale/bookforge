"""Whole-book outline generation: Claude proposes entries, planned threads and setups."""

from app.chapters import store as chapters
from app.errors import conflict
from app.llm import client as llm
from app.outline import store
from app.outline.models import (
    Outline,
    OutlineEntryInput,
    SetupInput,
    ThreadInput,
)
from app.outline.prompts import T
from app.outline.sections import (
    chapter_or_none,
    entry_text,
    require_original,
    section,
)
from app.projects import store as projects
from app.script_review import service as script_review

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
                },
                "required": ["title", "description"],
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


def generate_outline(
    slug: str, target_chapters: int | None = None, instructions: str = ""
) -> Outline:
    """Claude proposes the whole-book outline from script, Bible, genre and target length.
    Planned threads and setups are added as proposals for the author to confirm."""
    from app.generation import context  # Late import: context imports this module

    project = projects.get_project(slug)
    require_original(project)
    # The outline is built from the script: same gate as scene plans and drafts.
    script_review.require_ready(slug)
    t = T[project.language]
    current = store.get_outline(slug)
    written = [c for c in chapters.list_chapters(slug) if c.status == "approved"]
    parts = []
    if written:
        parts.append(
            section(
                t["written"],
                "\n\n".join(
                    f"### {c.number}. {c.title}".rstrip(". ") + f"\n\n{c.summary.strip()}"
                    for c in written
                ),
            )
        )
    if current.entries:
        parts.append(
            section(
                t["current_outline"],
                "\n\n".join(
                    f"### {e.number}. {e.title}".rstrip(". ") + f"\n\n{entry_text(e, t)}"
                    for e in current.entries
                ),
            )
        )
    if instructions.strip():
        parts.append(section(t["author_wishes"], instructions))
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
    outline = store.save_outline(slug, entries, target_chapters, generated=True)
    _replace_planned_proposals(slug, result, len(entries), written[-1].number if written else 0)
    return outline


def _replace_planned_proposals(slug: str, result: dict, total: int, last_written: int) -> None:
    """Unconfirmed planning proposals from an earlier outline are replaced by new ones."""
    for thread in store.list_threads(slug):
        if thread.proposed and not thread.events:
            store.delete_thread(slug, thread.id)
    for setup in store.list_setups(slug):
        if setup.proposed and (setup.planted_chapter or 0) > last_written:
            store.delete_setup(slug, setup.id)

    known = {th.title.casefold() for th in store.list_threads(slug)}
    for raw in result.get("threads") or []:
        title = str(raw.get("title", "")).strip()[:200]
        if not title or title.casefold() in known:
            continue
        known.add(title.casefold())
        store.create_thread(
            slug,
            ThreadInput(title=title, description=str(raw.get("description", "")), proposed=True),
        )
    known_setups = {s.description.casefold() for s in store.list_setups(slug)}
    for raw in result.get("setups") or []:
        description = str(raw.get("description", "")).strip()
        planted = chapter_or_none(raw.get("planted_chapter"), total)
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
                payoff_chapter=chapter_or_none(raw.get("payoff_chapter"), total),
                proposed=True,
            ),
        )
