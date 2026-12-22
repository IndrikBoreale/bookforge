"""Appendices of the exported book (character list, places, glossary, "Previously").

Built locally from the Story Bible (and the series Bible): only confirmed entries named in
an approved chapter are listed, with the Bible description unless the author (or Claude,
on request only) wrote an own text. Nothing calls Claude unless `generate` is asked for.
"""

import re
import threading

from app.appendix.models import (
    SECTION_OF,
    Appendix,
    AppendixEntry,
    AppendixUpdate,
    GeneratedAppendix,
    StoredAppendix,
)
from app.bible import store as bible
from app.bible.models import Entity
from app.chapters import store as chapters
from app.jsonfile import JsonDoc
from app.llm.typed import complete_model
from app.projects import store as projects
from app.projects.models import Project
from app.prompts import load_prompts

T = load_prompts("appendix")

# Saves read, change and write appendix.json; concurrent saves would lose changes or clash on
# the temporary file, so they run one at a time
_save_lock = threading.Lock()

store = JsonDoc(
    lambda slug: projects.project_dir(slug) / "appendix.json", StoredAppendix, StoredAppendix
)


def _book_text(slug: str) -> str:
    return "\n".join(
        chapters.current_content(slug, c.number)
        for c in chapters.list_chapters(slug)
        if c.status == "approved"
    )


def _named(entity: Entity, text: str) -> bool:
    names = [entity.name, *entity.aliases]
    return any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) for name in names)


def _entities(slug: str) -> list[Entity]:
    from app.series.bible import as_entities, for_project

    own = [e for e in bible.list_entities(slug) if e.status == "confirmed"]
    taken = {e.name.casefold() for e in own}
    series = [e for e in as_entities(for_project(slug)) if e.name.casefold() not in taken]
    text = _book_text(slug)
    found = [e for e in own + series if _named(e, text)]
    return sorted(found, key=lambda e: e.name.casefold())


def _is_sequel(project: Project) -> bool:
    return bool(project.series and project.volume and project.volume >= 2)


def previously_default(project: Project) -> str:
    """Summaries of the earlier volumes, one paragraph block per volume."""
    if not _is_sequel(project):
        return ""
    from app.series.recap import recap_text

    # recap_text starts with an instruction for Claude; the reader only gets the volumes
    blocks = []
    for part in recap_text(project).split("\n\n### ")[1:]:
        heading, _, body = part.partition("\n\n")
        blocks.append(f"**{heading.strip()}**\n\n{body.strip()}")
    return "\n\n".join(blocks)


def get_appendix(slug: str) -> Appendix:
    project = projects.get_project(slug)
    stored = store.load(slug)
    excluded = set(stored.excluded)
    entries = [
        AppendixEntry(
            entity_id=e.id,
            name=e.name,
            type=e.type,
            section=SECTION_OF[e.type],
            text=stored.texts.get(e.id, e.description).strip(),
            own_text=e.id in stored.texts,
            include=e.id not in excluded,
        )
        for e in _entities(slug)
    ]
    return Appendix(
        settings=stored.settings,
        entries=entries,
        is_sequel=_is_sequel(project),
        previously=stored.previously,
        previously_default=previously_default(project),
    )


def update_appendix(slug: str, data: AppendixUpdate) -> Appendix:
    projects.get_project(slug)
    with _save_lock:
        _apply(slug, data)
    return get_appendix(slug)


def _apply(slug: str, data: AppendixUpdate) -> None:
    stored = store.load(slug)
    if data.settings is not None:
        stored.settings = data.settings
    for entry in data.entries or []:
        if entry.text is None:
            stored.texts.pop(entry.entity_id, None)
        else:
            stored.texts[entry.entity_id] = entry.text.strip()
        excluded = set(stored.excluded) - {entry.entity_id}
        if not entry.include:
            excluded.add(entry.entity_id)
        stored.excluded = sorted(excluded)
    if data.previously is not None:
        stored.previously = data.previously.strip()
    store.save(slug, stored)


def remap(slug: str, old_id: int, new_id: int) -> None:
    """An entry moved to another Bible (series promotion or back) and has a new ID."""
    with _save_lock:
        stored = store.load(slug)
        if old_id not in stored.texts and old_id not in stored.excluded:
            return
        stored.texts = {new_id if i == old_id else i: text for i, text in stored.texts.items()}
        stored.excluded = sorted({new_id if i == old_id else i for i in stored.excluded})
        store.save(slug, stored)


def forget_series(slug: str) -> None:
    """Before a standalone book joins a series: texts and exclusions of entries of a former
    series would otherwise apply to whichever entry has that ID in the new one."""
    with _save_lock:
        stored = store.load(slug)
        if not any(i < 0 for i in [*stored.texts, *stored.excluded]):
            return
        stored.texts = {i: text for i, text in stored.texts.items() if i > 0}
        stored.excluded = [i for i in stored.excluded if i > 0]
        store.save(slug, stored)


def generate(slug: str) -> Appendix:
    """Claude rewrites the included entries as short spoiler-free lines and, for a sequel,
    the "Previously" text for readers. Explicit action of the author only."""
    project = projects.get_project(slug)
    current = get_appendix(slug)
    entries = [e for e in current.entries if e.include]
    t = T[project.language]
    listing = "\n".join(f"- [{e.entity_id}] {e.name} ({e.type}): {e.text}" for e in entries)
    recap = current.previously_default if current.is_sequel else ""
    prompt = t["task"].format(entries=listing or "-")
    if recap:
        prompt += "\n\n" + t["previously_task"].format(recap=recap)
    result = complete_model(
        GeneratedAppendix,
        profile="appendix",
        action="appendix",
        system=t["system"],
        prompt=prompt,
    )
    ids = {e.entity_id for e in entries}
    with _save_lock:
        stored = store.load(slug)
        for item in result.entries:
            if item.entity_id in ids and item.text.strip():
                stored.texts[item.entity_id] = item.text.strip()
        if recap and result.previously.strip():
            stored.previously = result.previously.strip()
        store.save(slug, stored)
    return get_appendix(slug)


def sections(slug: str) -> tuple[list[tuple[str, list[str]]], list[tuple[str, list[str]]]]:
    """(front matter, back matter) for the export: (heading key, paragraphs) each."""
    appendix = get_appendix(slug)
    settings = appendix.settings
    front: list[tuple[str, list[str]]] = []
    if settings.previously and appendix.is_sequel:
        text = appendix.previously or appendix.previously_default
        if text.strip():
            front.append(("previously", [p for p in text.split("\n\n") if p.strip()]))
    back: list[tuple[str, list[str]]] = []
    for section in ("characters", "places", "glossary"):
        if not getattr(settings, section):
            continue
        lines = [
            f"**{e.name}**" + (f" – {e.text}" if e.text else "")
            for e in appendix.entries
            if e.include and e.section == section
        ]
        if lines:
            back.append((section, lines))
    return front, back
