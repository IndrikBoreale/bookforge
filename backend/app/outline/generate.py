"""Whole-book outline generation and planning from the script: Claude proposes entries,
planned threads and setups."""

from pydantic import BaseModel

from app.chapters import store as chapters
from app.errors import conflict
from app.llm.blocks import system_text
from app.llm.schema import strict_schema
from app.llm.typed import complete_model
from app.outline import kept, length, pinned, store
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
    require_original,
    section,
    setup_line,
    thread_lines,
)
from app.projects import store as projects
from app.script_review import service as script_review
from app.variants import guards as variants

# --- Outline generation ------------------------------------------------------------


class _Chapter(BaseModel):
    title: str
    goal: str
    events: str
    pov: str
    target_words: int = 0


class _Thread(BaseModel):
    title: str
    description: str
    opened_chapter: int = 0
    resolved_chapter: int = 0


class _Setup(BaseModel):
    description: str
    payoff: str
    planted_chapter: int = 0
    payoff_chapter: int = 0


class _Outline(BaseModel):
    chapters: list[_Chapter]
    threads: list[_Thread]
    setups: list[_Setup]


class _NextOutline(_Outline, kept.NewEnds):
    """The answer if threads or setups stay whose planned end belongs to the old outline."""


class _NumberedChapter(_Chapter):
    number: int = 0


class _OpenOutline(_Outline):
    """The answer if chapters are kept: only the others, each with its number."""

    chapters: list[_NumberedChapter]


class _NextOpenOutline(_OpenOutline, kept.NewEnds):
    pass


class _Plan(BaseModel):
    threads: list[_Thread]
    setups: list[_Setup]


OUTLINE_SCHEMA = strict_schema(_Outline)
# Thinking at high effort counts too: 16,000 cut the outline of 10 chapters. Deriving threads and
# setups writes less, but thinks at the same effort about the same book.
OUTLINE_MAX_TOKENS = 64_000

# Threads and setups only (derived from the script without touching the outline).
PLAN_SCHEMA = strict_schema(_Plan)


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


def generate_outline(
    slug: str, target_chapters: int | None = None, instructions: str = ""
) -> Outline:
    """Claude proposes the whole-book outline from script, Bible, genre and target length.
    Planned threads and setups are added as proposals for the author to confirm. Those that stay
    are shown to Claude, and the unconfirmed ones get a new planned end. Chapters that stay
    (outline/pinned.py) are shown to Claude too, which then writes only the others."""
    from app.generation import context  # Late import: context imports this module

    project = projects.get_project(slug)
    require_original(project)
    # The outline is built from the script: same gate as scene plans and drafts.
    script_review.require_ready(slug)
    t = T[project.language]
    current = store.get_outline(slug)
    held = pinned.held(slug, current)
    pinned.check(held, current, target_chapters, project)
    written = [c for c in chapters.list_chapters(slug) if c.status == "approved"]
    parts = []
    basis = script_basis(slug, t)
    if basis:
        parts.append(basis)
    if written:
        parts.append(_written_section(written, t))
    parts += pinned.outline_sections(held, current, t)
    if instructions.strip():
        parts.append(section(t["author_wishes"], instructions))
    last_written = written[-1].number if written else 0
    known, new_ends = kept.prompt_parts(*_kept(slug, last_written), last_written, t)
    count, length_text = length.prompt_texts(project, target_chapters, t)
    keep = t["keep_written"]
    if held:
        keep = t["keep_pinned"].format(numbers=", ".join(map(str, held)))
    parts.append(t["outline_task"].format(count=count, length=length_text, keep=keep))
    parts += [*known, new_ends] if new_ends else known

    # The book context of the chapter pipeline, but as one text: with its own schema this call
    # shares no cache entry with others, and a one-hour write pays off only if the outline is
    # generated again 5 to 60 minutes later in more than six of ten cases.
    if held:
        answer = _NextOpenOutline if new_ends else _OpenOutline
    else:
        answer = _NextOutline if new_ends else _Outline
    result = complete_model(
        answer,
        profile="outline_generate",
        system=system_text([*context.system_blocks(project), t["outline_system"]]),
        prompt="\n\n".join(parts),
        max_tokens=OUTLINE_MAX_TOKENS,
    )
    if not result.chapters:
        raise conflict("outline.empty")
    new = []
    for c in result.chapters:
        entry = OutlineEntryInput(
            title=c.title[:200], goal=c.goal, events=c.events, pov=c.pov[:200]
        )
        entry.target_words = c.target_words or None  # Not checked: brought into the limits below
        new.append((getattr(c, "number", 0), entry))
    entries = pinned.merge(held, new)
    pinned.check_unchanged(slug, current)
    fixed = {number - 1 for number in held}
    targets = length.fit_targets([e.target_words for e in entries], project, fixed)
    for i, target in enumerate(targets):
        if i not in fixed:
            entries[i].target_words = target
    # Written chapters keep their real titles, a variant what it shares with its original.
    shared = {number for number in held if number < variants.first_open(slug)}
    for chapter in written:
        if chapter.number <= len(entries) and chapter.title and chapter.number not in shared:
            entries[chapter.number - 1].title = chapter.title
    stale = _planned_proposals(slug, last_written)
    outline = store.save_outline(slug, entries, target_chapters, generated=True)
    _replace_planned_proposals(slug, stale, result, len(entries), last_written)
    if isinstance(result, kept.NewEnds):
        kept.move_ends(slug, result, len(entries), last_written)
    return outline


def derive_plan(slug: str, instructions: str = "") -> DeriveResult:
    """Claude derives plot threads and setups from script and outline and assigns them to the
    outline's chapters (0 = flexible): what the story matrix shows.
    The outline itself stays unchanged. New items are proposals; unconfirmed planning proposals
    from an earlier run are replaced."""
    from app.generation import context  # Late import: context imports this module

    project = projects.get_project(slug)
    require_original(project)
    outline = store.get_outline(slug)
    if not outline.entries:
        raise conflict("outline.no_outline")
    script_review.require_ready(slug)
    t = T[project.language]
    written = [c for c in chapters.list_chapters(slug) if c.status == "approved"]
    last_written = written[-1].number if written else 0
    stale = _planned_proposals(slug, last_written)
    kept_threads, kept_setups = _kept(slug, last_written)

    parts = []
    basis = script_basis(slug, t)
    if basis:
        parts.append(basis)
    if written:
        parts.append(_written_section(written, t))
    parts += pinned.outline_sections({}, outline, t)
    if kept_threads or kept_setups:
        known = [thread_lines(kept_threads, t)] if kept_threads else []
        known += [setup_line(s, t) for s in kept_setups]
        parts.append(section(t["known_plan"], "\n".join(known)))
    if instructions.strip():
        parts.append(section(t["author_wishes"], instructions))
    parts.append(t["derive_task"])
    # As one text, see above
    result = complete_model(
        _Plan,
        profile="outline_derive",
        system=system_text([*context.system_blocks(project), t["derive_system"]]),
        prompt="\n\n".join(parts),
        max_tokens=OUTLINE_MAX_TOKENS,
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


def _kept(slug: str, last_written: int) -> tuple[list[PlotThread], list[Setup]]:
    """What a new planning run does not replace."""
    threads, setups = _planned_proposals(slug, last_written)
    stale_threads, stale_setups = {th.id for th in threads}, {s.id for s in setups}
    return (
        [th for th in store.list_threads(slug) if th.id not in stale_threads],
        [s for s in store.list_setups(slug) if s.id not in stale_setups],
    )


def _replace_planned_proposals(
    slug: str,
    stale: tuple[list[PlotThread], list[Setup]],
    result: _Plan | _Outline,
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
    for raw in result.threads:
        title = raw.title.strip()[:200]
        if not title or title.casefold() in known:
            continue
        known.add(title.casefold())
        opened, resolved = _ordered(
            chapter_or_none(raw.opened_chapter, total),
            chapter_or_none(raw.resolved_chapter, total),
        )
        store.create_thread(
            slug,
            ThreadInput(
                title=title,
                description=raw.description,
                planned_open_chapter=opened,
                planned_resolve_chapter=resolved,
                proposed=True,
            ),
        )
        summary.new_threads += 1
    known_setups = {s.description.casefold() for s in store.list_setups(slug)}
    for raw in result.setups:
        description = raw.description.strip()
        planted, payoff = _ordered(
            chapter_or_none(raw.planted_chapter, total),
            chapter_or_none(raw.payoff_chapter, total),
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
                payoff=raw.payoff,
                planted_chapter=planted,
                payoff_chapter=payoff,
                proposed=True,
            ),
        )
        summary.new_setups += 1
    return summary
