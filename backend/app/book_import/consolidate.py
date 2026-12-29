"""One look of Claude at everything an imported book proposes (M34): it merges duplicates, writes
the descriptions as of the end of the book and marks what is probably minor. The answer is checked
here and kept as a suggestion (`analysis.py`); the Bible changes only when the author accepts."""

import hashlib
from collections.abc import Callable, Collection
from datetime import UTC, datetime
from typing import get_args

from pydantic import BaseModel

from app.bible import store as bible
from app.bible.models import Entity, EntityType
from app.book_import import into_series
from app.book_import.analysis import Analysis, Merged, SeriesChange, Source, load, names, store
from app.costs.estimate import PROMPT_OVERHEAD, THINKING_ALLOWANCE, register_estimator, tokens
from app.generation.prompts import ENTITY_LABELS
from app.llm import profiles
from app.llm.tasks import error_code
from app.llm.typed import complete_model
from app.projects import store as projects
from app.prompts import load_prompts
from app.series import recap
from app.series.models import VolumeEntity

T = load_prompts("book_import")

# An entry of the answer takes about 120 tokens, so a call stays far below its ceiling, thinking
# included. A book with more entries takes several calls.
ENTRIES_PER_CALL = 200
ENTRY_TOKENS = 120
MAX_TOKENS = 64_000


class _Entry(BaseModel):
    sources: list[int]
    name: str
    description: str
    minor: bool


class _Series(BaseModel):
    name: str
    description: str


class Consolidated(BaseModel):
    entries: list[_Entry]
    series: list[_Series]


class Part(BaseModel):
    """What one call reads. `first` and `last`: it answers only for these proposals, the others
    are there to find duplicates."""

    entries: list[Entity] = []
    series: list[VolumeEntity] = []
    first: int | None = None
    last: int | None = None


def parts(slug: str) -> list[Part]:
    """Duplicates have the same type, so the types can be split over calls. Nothing for a plot
    variant: its original has the same entries, and adopting it could not follow a merge."""
    if projects.is_variant(slug):
        return []
    proposals = [e for e in bible.list_entities(slug) if e.status == "proposed"]
    series = into_series.undescribed(slug)
    found = [Part()]
    for kind in get_args(EntityType):
        own = sorted((e for e in proposals if e.type == kind), key=lambda e: e.id)
        known = [e for e in series if e.type == kind]
        if len(own) > ENTRIES_PER_CALL:
            for i in range(0, len(own), ENTRIES_PER_CALL):
                chunk = own[i : i + ENTRIES_PER_CALL]
                shown = known if i == 0 else []
                found.append(Part(entries=own, series=shown, first=chunk[0].id, last=chunk[-1].id))
            found.append(Part())
            continue
        if len(found[-1].entries) + len(own) > ENTRIES_PER_CALL:
            found.append(Part())
        found[-1].entries += own
        found[-1].series += known
    return [p for p in found if p.entries or p.series]


def _aliases(t: dict, aliases: list[str]) -> str:
    return t["aliases"].format(names=", ".join(aliases)) if aliases else ""


def _prompts(slug: str, part: Part) -> tuple[str, str]:
    """The chapter summaries, which all calls share, and the rest."""
    lang = projects.get_project(slug).language
    t, labels = T[lang], ENTITY_LABELS[lang]
    entries = [
        t["line"].format(
            id=e.id,
            type=labels[e.type],
            name=e.name,
            aliases=_aliases(t, e.aliases),
            chapter=e.first_chapter or "?",
            description=e.description,
        )
        for e in part.entries
    ]
    series = [
        t["series_line"].format(
            type=labels[e.type],
            name=e.name,
            aliases=_aliases(t, e.aliases),
            description=e.description,
        )
        for e in part.series
    ]
    texts = [
        f"## {t['entries']}\n\n" + ("\n".join(entries) or t["none"]),
        f"## {t['series']}\n\n" + ("\n".join(series) or t["none"]),
        t["task"],
    ]
    if part.first is not None:
        texts.append(t["range"].format(first=part.first, last=part.last))
    return f"## {t['summaries']}\n\n{recap._chapter_summaries(slug, lang)}", "\n\n".join(texts)


def _ask(slug: str, prompts: tuple[str, str], shared: bool) -> Consolidated:
    summaries, rest = prompts
    return complete_model(
        Consolidated,
        profile="import_consolidate",
        action="import_consolidate",
        system=T[projects.get_project(slug).language]["system"],
        prompt=rest if shared else f"{summaries}\n\n{rest}",
        # Only worth a cache entry if another call reads it
        prefix=summaries if shared else None,
        max_tokens=MAX_TOKENS,
    )


def _sources(ids: list[int], free: dict[int, Entity]) -> list[Entity]:
    """The proposals of one entry: known, not used yet, of one type and with one voice profile."""
    found: list[Entity] = []
    for i in ids:
        entity = free.get(i)
        if entity is None or entity in found or (found and entity.type != found[0].type):
            continue
        if not entity.voice.empty and any(not e.voice.empty for e in found):
            continue
        found.append(entity)
    for entity in found:
        del free[entity.id]
    return sorted(found, key=lambda e: e.id)


def _checked(asked: list[Part], answers: list[Consolidated]) -> Analysis:
    result = Analysis(created_at=datetime.now(UTC))
    free = {e.id: e for part in asked for e in part.entries}
    series = {e.name.casefold(): e for part in asked for e in part.series}
    for answer in answers:
        for entry in answer.entries:
            sources = _sources(entry.sources, free)
            if not sources:
                continue
            known = {n.casefold(): n for n in names(sources)}
            result.entries.append(
                Merged(
                    sources=[Source(id=e.id, updated_at=e.updated_at) for e in sources],
                    name=known.get(entry.name.strip().casefold(), sources[0].name),
                    description=entry.description.strip(),
                    minor=entry.minor,
                )
            )
        for change in answer.series:
            found = series.get(change.name.strip().casefold())
            text = change.description.strip()
            if found and text and text != found.description:
                del series[found.name.casefold()]
                result.series.append(
                    SeriesChange(
                        type=found.type,
                        name=found.name,
                        before=found.description,
                        description=text,
                    )
                )
    return result


def run(slug: str, progress: Callable[[int], None] = lambda done: None) -> None:
    """Asks Claude and keeps the suggestion. A failed run is noted for the review page and leaves
    the suggestion of an earlier one."""
    before = load(slug)
    paid: dict[str, dict] = {}
    try:
        asked = parts(slug)
        answers = []
        for i, part in enumerate(asked):
            progress(i)
            prompts = _prompts(slug, part)
            key = hashlib.sha256("\n".join(prompts).encode()).hexdigest()
            if known := before.paid.get(key):
                answer = Consolidated.model_validate(known)
            else:
                answer = _ask(slug, prompts, shared=len(asked) > 1)
            paid[key] = answer.model_dump()
            answers.append(answer)
        store.save(slug, _checked(asked, answers))
    except Exception as exc:
        failed = {"error": error_code(exc), "paid": before.paid | paid}
        store.save(slug, before.model_copy(update=failed))
        raise


def estimate(slug: str, _chapter: int | None = None, _exclude: Collection[str] = ()):
    model, asked = profiles.model("import_consolidate"), parts(slug)
    inp = sum(sum(tokens(text, model) for text in _prompts(slug, p)) for p in asked)
    out = sum(len(p.entries) for p in asked if p.first is None) * ENTRY_TOKENS
    out += sum(ENTRIES_PER_CALL * ENTRY_TOKENS for p in asked if p.first is not None)
    calls = len(asked)
    return (
        model,
        False,
        calls,
        inp + calls * PROMPT_OVERHEAD,
        out + calls * THINKING_ALLOWANCE,
    )


register_estimator("import_consolidate", estimate)
