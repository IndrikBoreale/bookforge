"""The confirmed entries of an imported volume join the series Bible (M34). An entry the series
already has is brought together with it: its description applies from this volume on, and what the
volume stores for its own entry follows to the one of the series. If something would be lost that
way, the entry stays in the volume."""

from app import story_data
from app.appendix import service as appendix
from app.bible import store as volume_bible
from app.bible.models import Entity
from app.book_import.review_models import SeriesChanges
from app.projects import store as projects
from app.projects.db import connect
from app.series import bible, order
from app.series import store as series_store
from app.series.models import OverrideInput, Series, SeriesEntity, SeriesEntityUpdate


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
    moved = bible.promote_all(series.slug, slug).promoted
    described, kept = [], []
    for entity in _confirmed(slug):  # Only those with a name the series has are left
        changed = _bring_together(series.slug, slug, entity)
        if changed is None:
            kept.append(entity.name)
        else:
            (described if changed else moved).append(entity.name)
    return SeriesChanges(moved=moved, described=described, kept=kept)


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
    key = (entity.name.casefold(), entity.type)
    found = next((e for e in entries if (e.name.casefold(), e.type) == key), None)
    if found is None or found.first_volume > len(series.volumes):  # Planned for a later volume
        return None
    if not entity.voice.empty and entity.voice != found.voice:
        return None
    if entity.always_include and not found.always_include:
        return None
    own = next((o for o in found.overrides if o.volume == slug), None)
    if own is not None:  # Of the author, unless it is from an interrupted run
        same = own.description == entity.description or not entity.description
        if not same or {**own.attributes, **entity.attributes} != own.attributes:
            return None
    return None if _stored_for_both(slug, entity.id, -found.id) else found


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
def _bring_together(series_slug: str, slug: str, entity: Entity) -> bool | None:
    """Whether the series describes its entry anew; None if the entry has to stay. Every step can
    be repeated, and the entry of the volume goes last."""
    series = series_store.get_series(series_slug)
    entries = bible.list_entities(series_slug)
    found = _match(series, slug, entity, entries)
    if found is None:
        return None
    number = series.volumes.index(slug) + 1
    later = found.first_volume > number
    if later:  # It now begins here, and the volume it began with keeps its description
        begins = series.volumes[found.first_volume - 1]
        if all(o.volume != begins for o in found.overrides):
            described = OverrideInput(description=found.description)
            bible.set_override(series_slug, found.id, begins, described)
    taken = {name for e in entries for name in _names(e)}
    aliases = [a for a in entity.aliases if a.casefold() not in taken]
    if later or aliases:
        found = bible.update_entity(
            series_slug,
            found.id,
            SeriesEntityUpdate(
                aliases=[*found.aliases, *aliases],
                first_volume=min(found.first_volume, number),
            ),
        )
    changed = _describe(series, slug, entity, found, always=later)
    bible.remap(slug, entity.id, -found.id)
    volume_bible.delete_entity(slug, entity.id)
    return changed


def _describe(
    series: Series, slug: str, entity: Entity, found: SeriesEntity, *, always: bool
) -> bool:
    """`always`: also without a description, else a later volume's would show here."""
    seen = bible.as_seen(found, series.volumes, slug)
    description = entity.description if entity.description or always else seen.description
    attributes = {**seen.attributes, **entity.attributes}
    if (description, attributes) == (seen.description, seen.attributes):
        return False
    applied = next((o for o in found.overrides if o.volume == seen.override_from), None)
    override = OverrideInput(
        description=description,
        attributes={**(applied.attributes if applied else {}), **entity.attributes},
    )
    bible.set_override(series.slug, found.id, slug, override)
    return True
