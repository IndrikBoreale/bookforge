"""What Claude's merge (`consolidate.py`) suggests for an imported book, kept in
`import_review.json`, and what of it still holds (M34).

A proposal is known by its ID and the time it was last changed: one the author edited, confirmed or
deleted since is no longer part of a suggestion. Entries of the series are noted by name, so a
restored backup needs no mapping."""

import logging
import threading
from datetime import datetime

from pydantic import BaseModel, Field

from app.bible import store as bible
from app.bible.models import Entity, EntityType
from app.book_import import into_series
from app.book_import.review_models import ReviewEntry, ReviewSeriesChange, ReviewSource
from app.jsonfile import JsonDoc
from app.projects import store as projects

log = logging.getLogger(__name__)

FILE = "import_review.json"
# Accepting and starting an import or an analysis: one ends before another begins
deciding = threading.Lock()


class Source(BaseModel):
    id: int
    updated_at: datetime


class Merged(BaseModel):
    """One entry made of one or more proposals. An empty description: what they say stays."""

    sources: list[Source]
    name: str
    description: str
    minor: bool


class SeriesChange(BaseModel):
    type: EntityType
    name: str
    before: str
    description: str


class Analysis(BaseModel):
    # None: there is no result yet
    created_at: datetime | None = None
    entries: list[Merged] = Field(default_factory=list)
    series: list[SeriesChange] = Field(default_factory=list)
    error: str | None = Field(default=None, description="Error code of the last run.")
    # Answers of a run that failed later, by what was asked: the next one does not pay them again
    paid: dict[str, dict] = Field(default_factory=dict)


store = JsonDoc(lambda slug: projects.project_dir(slug) / FILE, Analysis, Analysis, lenient=False)


def load(slug: str) -> Analysis:
    """A damaged file is an analysis that failed, not one that never was."""
    try:
        return store.load(slug)
    except ValueError:
        log.warning("The analysis of the imported %s cannot be read", slug, exc_info=True)
        return Analysis(error="book_import.unreadable")


def join_texts(*texts: str, between: str = " ") -> str:
    """All of them, the same one once."""
    return between.join(dict.fromkeys(text for t in texts if (text := t.strip())))


def names(entities: list[Entity]) -> list[str]:
    """Every name and alias once, those of the first entry first."""
    found: dict[str, str] = {}
    for name in [e.name for e in entities] + [a for e in entities for a in e.aliases]:
        found.setdefault(name.casefold(), name)
    return list(found.values())


def _merged(suggestion: Merged, sources: list[Entity]) -> ReviewEntry:
    known = names(sources)
    chapters = [e.first_chapter for e in sources if e.first_chapter]
    return ReviewEntry(
        id=sources[0].id,
        type=sources[0].type,
        # Its entry may be gone by now
        name=(name := suggestion.name if suggestion.name in known else sources[0].name),
        aliases=[n for n in known if n != name],
        description=suggestion.description or join_texts(*(e.description for e in sources)),
        first_chapter=min(chapters, default=None),
        analysed=True,
        minor=suggestion.minor,
        merged_from=[_plain(e) for e in sources] if len(sources) > 1 else [],
    )


def _plain(entity: Entity) -> ReviewSource:
    return ReviewSource.model_validate(entity.model_dump())


def entries(analysis: Analysis, entities: list[Entity]) -> list[ReviewEntry]:
    """The proposals among `entities` as the review page lists them. A merged one has the ID of
    its first proposal."""
    open_ = {e.id: e for e in entities if e.status == "proposed"}
    found = []
    for suggestion in analysis.entries:
        sources = [
            open_.pop(s.id)
            for s in suggestion.sources
            if s.id in open_ and open_[s.id].updated_at == s.updated_at
        ]
        if sources:
            found.append(_merged(suggestion, sources))
    found += [ReviewEntry.model_validate(e.model_dump()) for e in open_.values()]
    return sorted(found, key=lambda e: (e.type, e.name.casefold(), e.id))


def series_changes(slug: str, analysis: Analysis) -> list[ReviewSeriesChange]:
    """The new descriptions that still fit: the volume sees what Claude saw, and nobody described
    the entry for this volume."""
    if not analysis.series:
        return []
    open_ = {(e.name.casefold(), e.type): e for e in into_series.undescribed(slug)}
    return [
        ReviewSeriesChange(id=-entry.id, **change.model_dump())
        for change in analysis.series
        if (entry := open_.get((change.name.casefold(), change.type)))
        and entry.description == change.before
    ]


def waiting(slug: str) -> int:
    """How many decisions the review page asks for."""
    analysis = load(slug)
    listed = entries(analysis, bible.list_entities(slug))
    return len(listed) + len(series_changes(slug, analysis))


def forget_series(slug: str, decided: list[ReviewSeriesChange]) -> None:
    """The author decided about these: they are not shown again."""
    keys = {(c.name, c.type) for c in decided}
    analysis = load(slug)
    analysis.series = [c for c in analysis.series if (c.name, c.type) not in keys]
    store.save(slug, analysis)
