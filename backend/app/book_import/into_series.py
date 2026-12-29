"""The confirmed entries of an imported volume join the series Bible (M34). An entry the series
already has is brought together with it: its description applies from this volume on, and what the
volume stores for its own entry follows to the one of the series. If something would be lost that
way, the entry stays in the volume."""

import json
from typing import Literal

from app import story_data
from app.appendix import service as appendix
from app.bible import store as volume_bible
from app.bible.models import Entity
from app.book_import.review_models import SeriesChanges
from app.projects import store as projects
from app.projects.db import connect, writing
from app.series import beginning, bible, order
from app.series import db as series_db
from app.series import store as series_store
from app.series.models import EntityOverride, OverrideInput, Series, SeriesEntity, VolumeEntity

type Outcome = Literal["moved", "described", "unchanged", "kept"]


def target(slug: str) -> Series | None:
    """The series whose Bible the volume fills. A plot variant only reads that of its original."""
    return None if projects.is_variant(slug) else series_store.find_series_of(slug)


def waiting(series: Series, slug: str) -> int:
    """Confirmed entries `move` would bring into the series."""
    entries = bible.list_entities(series.slug)
    return sum(
        _free(entity, entries) or _match(series, slug, entity, entries) is not None
        for entity in _confirmed(slug)
    )


def move(series: Series, slug: str) -> SeriesChanges:
    changes = SeriesChanges(moved=bible.promote_all(series.slug, slug).promoted)
    for entity in _confirmed(slug):  # Only those with a name the series has are left
        if outcome := _bring_together(series.slug, slug, entity.id):
            getattr(changes, outcome).append(entity.name)
    return changes


def undescribed(slug: str) -> list[VolumeEntity]:
    """Entries of the series the volume sees and nobody described for it: none that begins with it
    and none with a description of its own. The others may get a new one from this volume on."""
    series = target(slug)
    if series is None:
        return []
    number = series.volumes.index(slug) + 1
    return [
        e
        for e in bible.volume_entities(series.slug, slug)
        if e.first_volume != number and e.override_from != slug
    ]


@order.locked
def describe_anew(slug: str, entity_id: int, before: str, description: str) -> bool:
    """Describes an entry of the series from this volume on, if the volume still sees `before`.
    The entry occurs in this book, so the volume is noted as a holder: if it is moved ahead of the
    one the entry began with, both go on seeing what they saw (`beginning.py`)."""
    series = target(slug)
    found = next((e for e in undescribed(slug) if e.id == entity_id), None)
    if series is None or found is None or found.description != before:
        return False
    applied = next((o for o in found.overrides if o.volume == found.override_from), None)
    attributes = applied.attributes if applied else {}
    data = OverrideInput(description=description, attributes=attributes)
    bible.set_override(series.slug, entity_id, slug, data)
    with series_db.connect(series.slug) as conn:
        beginning.hold(conn, entity_id, slug, described=True)
    return True


def _confirmed(slug: str) -> list[Entity]:
    return [e for e in volume_bible.list_entities(slug) if e.status == "confirmed"]


def _names(entity: Entity | SeriesEntity) -> set[str]:
    return {n.casefold() for n in [entity.name, *entity.aliases]}


def _free(entity: Entity, entries: list[SeriesEntity]) -> bool:
    return not any(_names(entity) & _names(e) for e in entries)


def _match(
    series: Series, slug: str, entity: Entity, entries: list[SeriesEntity]
) -> SeriesEntity | None:
    """The entry of the series with this name, if the two can become one without a loss."""
    named = [e for e in entries if _names(entity) & _names(e)]
    key = (entity.name.casefold(), entity.type)
    # With a second one, an alias would be lost
    if len(named) != 1 or (named[0].name.casefold(), named[0].type) != key:
        return None
    [found] = named
    if found.first_volume > len(series.volumes):  # Planned for a volume still to come
        return None
    if not entity.voice.empty and entity.voice != found.voice:
        return None
    if entity.always_include and not found.always_include:
        return None
    # What the author wrote for this volume stays; after an interrupted run it says the same
    own = next((o for o in found.overrides if o.volume == slug), None)
    if own is None and found.first_volume == series.volumes.index(slug) + 1:
        own = found
    if own is not None and not _fits(own, entity):
        return None
    return None if _stored_for_both(slug, entity.id, -found.id) else found


def _fits(own: SeriesEntity | EntityOverride, entity: Entity) -> bool:
    """The entity says nothing else than `own`, though it may say more."""
    same = not (own.description and entity.description) or own.description == entity.description
    return same and {**entity.attributes, **own.attributes} == {
        **own.attributes,
        **entity.attributes,
    }


def _stored_for_both(slug: str, own_id: int, series_id: int) -> bool:
    """Something of the same kind for both entries, e.g. two states in one chapter."""
    texts = appendix.store.load(slug).texts
    if own_id in texts and series_id in texts:
        return True
    translations = [p.slug for p in projects.list_projects() if p.translation_of == slug]
    places = [(slug, t, c) for t, c in story_data.ENTRIES.items() if t != "glossary"]
    places += [(translation, "glossary", ("source_id",)) for translation in translations]
    for project, table, columns in places:
        with connect(project) as conn:
            ids = {
                row[0]
                for column in columns
                for row in conn.execute(
                    f"SELECT {column} FROM {table} WHERE {column} IN (?, ?)", (own_id, series_id)
                )
            }
        if len(ids) == 2:
            return True
    return False


@order.locked
def _bring_together(series_slug: str, slug: str, entity_id: int) -> Outcome | None:
    """None if the entry was changed elsewhere and there is nothing left to do. The series is
    changed in one step, and the entry of the volume goes last, so this can be repeated."""
    entity = next((e for e in _confirmed(slug) if e.id == entity_id), None)
    if entity is None:
        return None
    volumes = bible._require_volume(series_slug, slug, writing=True)
    entries = bible.list_entities(series_slug)
    found = _match(series_store.get_series(series_slug), slug, entity, entries)
    if found is None:
        return "kept"
    outcome = _describe(series_slug, volumes, slug, entity, found)
    bible.remap(slug, entity.id, -found.id)
    if _remove(slug, entity):
        return outcome
    bible.remap(slug, -found.id, entity.id)  # It stays, with what is stored for it
    return "kept"


def _remove(slug: str, entity: Entity) -> bool:
    """Not if the author changed the entry meanwhile."""
    with writing(slug) as conn:
        cur = conn.execute(
            "DELETE FROM entities WHERE id = ? AND updated_at = ?",
            (entity.id, entity.updated_at.isoformat()),
        )
        gone = conn.execute("SELECT 1 FROM entities WHERE id = ?", (entity.id,)).fetchone() is None
    return cur.rowcount > 0 or gone


def _describe(
    series_slug: str, volumes: list[str], slug: str, entity: Entity, found: SeriesEntity
) -> Outcome:
    number = volumes.index(slug) + 1
    seen = bible.as_seen(found, volumes, slug)
    description = entity.description or seen.description
    attributes = {**seen.attributes, **entity.attributes}
    changed = (description, attributes) != (seen.description, seen.attributes)
    known = {*_names(found)}
    aliases = [a for a in entity.aliases if a.casefold() not in known]
    with series_db.connect(series_slug) as conn:
        beginning.join(conn, found.id, slug)
        if found.first_volume > number:
            changed = True
            beginning.begin_with(
                conn, found, volumes, number, entity.description, entity.attributes
            )
        elif changed and found.first_volume == number and seen.override_from is None:
            text = json.dumps(attributes, ensure_ascii=False)
            beginning.change(conn, found.id, description=description, attributes=text)
        elif changed:
            applied = next((o for o in found.overrides if o.volume == seen.override_from), None)
            own = {**(applied.attributes if applied else {}), **entity.attributes}
            beginning.describe(conn, found.id, slug, description, own)
        if aliases:
            text = json.dumps([*found.aliases, *aliases], ensure_ascii=False)
            beginning.change(conn, found.id, aliases=text)
    if changed:
        return "described"
    # Brought by this volume: from a run that was interrupted
    return "moved" if found.origin == slug else "unchanged"
