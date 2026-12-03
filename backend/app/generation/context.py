"""Builds the context for Claude: stable system part (cached) and chapter-specific request."""

import logging

from app.bible import store as bible
from app.chapters import store as chapters
from app.generation.prompts import ENTITY_LABELS, T
from app.genres import service as genres
from app.outline import length
from app.outline import service as outline
from app.outline import store as outline_store
from app.projects import store as projects
from app.projects.models import Project
from app.script_review import service as script_review
from app.style.passages import search
from app.text.analysis import words

log = logging.getLogger(__name__)

PREVIOUS_TAIL_WORDS = 1200
EXAMPLE_COUNT = 3


def _section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}\n"


def bible_text(slug: str, lang: str) -> str:
    t = T[lang]
    labels = ENTITY_LABELS[lang]
    lines = []
    for e in bible.list_entities(slug) + series_entities(slug):
        line = f"- **{e.name}** ({labels[e.type]}"
        if e.status == "proposed":
            line += f", {t['proposed']}"
        if e.first_chapter:
            line += f", {t['first_chapter']} {e.first_chapter}"
        line += ")"
        if e.aliases:
            line += f" [{t['aliases']}: {', '.join(e.aliases)}]"
        if e.description:
            line += f": {e.description}"
        if e.attributes:
            line += " " + "; ".join(f"{k}: {v}" for k, v in e.attributes.items())
        lines.append(line)
    return "\n".join(lines) or t["no_bible"]


def series_entities(slug: str) -> list:
    """M18: series Bible entries visible in this volume; the volume's own entries win."""
    from app.series.bible import as_entities, for_project

    local = {n.casefold() for e in bible.list_entities(slug) for n in [e.name, *e.aliases]}
    return [e for e in as_entities(for_project(slug)) if e.name.casefold() not in local]


def script_text(slug: str, lang: str) -> str:
    parts = []
    for f in projects.list_script_files(slug):
        parts.append(f"### {f.name}\n\n{projects.read_script_file(slug, f.name).strip()}")
    return "\n\n".join(parts) or T[lang]["no_script"]


def system_prompt(project: Project) -> str:
    """Stays the same for all calls for a chapter so the prompt cache applies."""
    lang = project.language
    t = T[lang]
    profile = project.style_profile
    parts = [
        t["role"],
        _section(t["style"], profile.guideline or t["no_guideline"]),
        t["targets"].format(
            target=project.style.sentence_length_target, max=project.style.sentence_length_max
        ),
    ]
    genre = genres.prompt_section(project)
    if genre:
        parts.insert(2, _section(t["genre"], genre))
    if profile.preferred_words:
        parts.append(_section(t["preferred"], ", ".join(profile.preferred_words)))
    if profile.forbidden_words:
        parts.append(_section(t["forbidden"], ", ".join(profile.forbidden_words)))
    if project.naming_rules:
        parts.append(_section(t["naming"], "\n".join(f"- {r}" for r in project.naming_rules)))
    learned = learned_rules(project.language, project.genre, project.extra_genres)
    if learned:
        parts.append(_section(t["learned"], "\n".join(f"- {r}" for r in learned)))
    parts.append(_section(t["script"], script_text(project.slug, lang)))
    decisions = script_review.decisions_text(project.slug)
    if decisions:
        parts.append(_section(t["script_decisions"], decisions))
    from app.series.recap import recap_section

    recap = recap_section(project)
    if recap:
        parts.append(recap)
    parts.append(_section(t["bible"], bible_text(project.slug, lang)))
    return "\n\n".join(parts)


def learned_rules(
    language: str, genre: str | None = None, extra_genres: list[str] | tuple = ()
) -> list[str]:
    from app.learning.service import active_rules

    return [r.text for r in active_rules(language, genre, extra_genres)]


def _tail(text: str, n_words: int) -> str:
    tokens = text.split()
    if len(tokens) <= n_words:
        return text
    return "… " + " ".join(tokens[-n_words:])


def _earlier_text(chapter, t: dict) -> str:
    """Summary of an accepted chapter. Chapters planned ahead but not written yet
    contribute their plan, so scene plans for later chapters build on it."""
    if chapter.summary.strip():
        return chapter.summary.strip()
    plan = "\n\n".join(p for p in (chapter.brief.strip(), chapter.beats.strip()) if p)
    return f"({t['planned_only']})\n\n{plan}" if plan else f"({t['planned_only']})"


def chapter_context(project: Project, number: int, include_examples: bool = True) -> str:
    """Chapter-specific part: previous chapters, notes, scene plan, style examples."""
    slug = project.slug
    lang = project.language
    t = T[lang]
    chapter = chapters.get_chapter(slug, number)
    earlier = [c for c in chapters.list_chapters(slug) if c.number < number]
    parts = []
    if earlier:
        summaries = "\n\n".join(
            f"### {t['chapter'].format(number=c.number)}"
            + (f": {c.title}" if c.title else "")
            + f"\n\n{_earlier_text(c, t)}"
            for c in earlier
        )
        parts.append(_section(t["summaries"], summaries))
        previous = chapters.current_content(slug, earlier[-1].number)
        if previous.strip():
            parts.append(_section(t["previous_end"], _tail(previous, PREVIOUS_TAIL_WORDS)))

    head = t["chapter"].format(number=number)
    lines = [f"# {head}"]
    if chapter.title:
        lines.append(f"{t['title']}: {chapter.title}")
    parts.append("\n".join(lines))
    plan = outline.context_section(project, number)  # M11: outline, threads, setups
    if plan:
        parts.append(plan)
    if chapter.brief.strip():
        parts.append(_section(t["brief"], chapter.brief))
    if chapter.beats.strip():
        parts.append(_section(t["beats"], chapter.beats))
    # M12: timeline and character state as of the previous chapter
    from app.timeline.service import context_section

    state = context_section(project, number)
    if state:
        parts.append(state)

    if include_examples:
        examples = style_examples(project, chapter.beats or chapter.brief)
        if examples:
            parts.append(_section(t["examples"], "\n\n---\n\n".join(examples)))
    return "\n\n".join(parts)


def style_examples(project: Project, query: str) -> list[str]:
    from app.learning.exemplars import item_for_project

    item_ids = [s.item_id for s in project.style_profile.sources]
    own = item_for_project(project.slug)
    if own is not None and own not in item_ids:
        item_ids.append(own)
    if not item_ids or len(words(query)) < 3:
        return []
    try:
        hits = search(query, item_ids, limit=EXAMPLE_COUNT)
    except Exception:
        # Without an embedding model, continue without examples.
        log.warning("Style examples not available", exc_info=True)
        return []
    return [h["text"] for h in hits]


def target_words(project: Project, number: int | None = None) -> int:
    """Word target of a chapter: its outline target, else the guide value (both within
    the project's length limits)."""
    outline = outline_store.get_outline(project.slug)
    entry = next((e for e in outline.entries if e.number == number), None)
    if entry is not None and entry.target_words:
        return length.clamp(entry.target_words, project.length)
    return length.guide_words(project, len(outline.entries) or None)
