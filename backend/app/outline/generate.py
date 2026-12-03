"""Whole-book outline generation and planning from the script: Claude proposes entries,
planned threads and setups."""

from app.chapters import store as chapters
from app.errors import conflict
from app.llm import client as llm
from app.outline import length, store
from app.outline.models import (
    DeriveResult,
    Outline,
    OutlineEntryInput,
    PlotThread,
    Setup,
    SetupInput,
    ThreadInput,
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
                    "target_words": {"type": "integer"},
                },
                "required": ["title", "goal", "events", "pov", "target_words"],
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


def _int(value: object) -> int | None:
    try:
        return int(value) or None  # type: ignore[call-overload]
    except (TypeError, ValueError):
        return None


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
    return section(t["script_basis"], "\n\n".join(blocks)) if blocks else ""


def _written_section(written: list, t: dict) -> str:
    return section(
        t["written"],
        "\n\n".join(
            f"### {c.number}. {c.title}".rstrip(". ") + f"\n\n{c.summary.strip()}" for c in written
        ),
    )


def _outline_section(outline: Outline, t: dict) -> str:
    return section(
        t["current_outline"],
        "\n\n".join(
            f"### {e.number}. {e.title}".rstrip(". ") + f"\n\n{entry_text(e, t)}"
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
    require_original(project)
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
        parts.append(section(t["author_wishes"], instructions))
    count, length_text = length.prompt_texts(project, target_chapters, t)
    parts.append(t["outline_task"].format(count=count, length=length_text))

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
    targets = length.fit_targets([_int(c.get("target_words")) for c in raw_chapters], project)
    for entry, target in zip(entries, targets, strict=True):
        entry.target_words = target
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
    require_original(project)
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
        parts.append(section(t["known_plan"], "\n".join(known)))
    if instructions.strip():
        parts.append(section(t["author_wishes"], instructions))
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
            chapter_or_none(raw.get("opened_chapter"), total),
            chapter_or_none(raw.get("resolved_chapter"), total),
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
            chapter_or_none(raw.get("planted_chapter"), total),
            chapter_or_none(raw.get("payoff_chapter"), total),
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
