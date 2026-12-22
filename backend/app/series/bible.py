"""Series Bible: entities shared by all volumes of a series (data/series/<slug>/series.db).

- An entity is visible from its first volume on (first_volume <= volume number).
- A volume can override description and attributes for its time; the override applies
  from that volume on until a later volume overrides the entity again.
- Volume additions live in the volume's own Bible and are promoted into the series Bible
  when the chapter that introduced them is approved (or manually)."""

import json
import logging
import sqlite3
from pathlib import Path

from app.appendix import service as appendix
from app.bible import store as volume_bible
from app.bible.models import Entity, EntityCreate
from app.clarify import store as clarify
from app.clock import now_iso
from app.db import open_sqlite, row_to_dict
from app.errors import AppError, bad_request, conflict, not_found
from app.projects import store as projects
from app.relations import store as relations
from app.series import glossary
from app.series.db import MIGRATIONS, connect
from app.series.models import (
    EntityOverride,
    OverrideInput,
    PromoteResult,
    SeriesEntity,
    SeriesEntityCreate,
    SeriesEntityUpdate,
    VolumeEntity,
)
from app.timeline import store as timeline
from app.variants import guards as variants

log = logging.getLogger(__name__)


def _overrides(conn: sqlite3.Connection) -> dict[int, list[EntityOverride]]:
    result: dict[int, list[EntityOverride]] = {}
    for row in conn.execute("SELECT * FROM entity_overrides ORDER BY volume"):
        result.setdefault(row["entity_id"], []).append(
            EntityOverride.model_validate(row_to_dict(row, json_fields=("attributes",)))
        )
    return result


def _all(conn: sqlite3.Connection) -> list[SeriesEntity]:
    overrides = _overrides(conn)
    rows = conn.execute("SELECT * FROM entities ORDER BY type, name COLLATE NOCASE").fetchall()
    entities = []
    for row in rows:
        data = row_to_dict(
            row, json_fields=("aliases", "attributes", "voice"), bool_fields=("always_include",)
        )
        data["overrides"] = overrides.get(data["id"], [])
        entities.append(SeriesEntity.model_validate(data))
    return entities


def _check_names(conn: sqlite3.Connection, names: list[str], exclude_id: int | None) -> None:
    wanted = {n.casefold(): n for n in names}
    for entity in _all(conn):
        if entity.id == exclude_id:
            continue
        for existing in [entity.name, *entity.aliases]:
            if existing.casefold() in wanted:
                raise conflict(
                    "series.name_conflict",
                    name=wanted[existing.casefold()],
                    entity=entity.name,
                    entity_id=entity.id,
                )


def list_entities(slug: str) -> list[SeriesEntity]:
    with connect(slug) as conn:
        return _all(conn)


def read_file(path: Path) -> list[SeriesEntity]:
    """Entities of a series.db outside the series folders (an extracted backup)."""
    if not path.is_file():
        return []
    with open_sqlite(path, MIGRATIONS) as conn:
        return _all(conn)


def get_entity(slug: str, entity_id: int) -> SeriesEntity:
    entity = next((e for e in list_entities(slug) if e.id == entity_id), None)
    if entity is None:
        raise not_found("bible.entity_not_found", id=entity_id)
    return entity


def create_entity(slug: str, data: SeriesEntityCreate, origin: str | None = None) -> SeriesEntity:
    now = now_iso()
    with connect(slug) as conn:
        _check_names(conn, [data.name, *data.aliases], exclude_id=None)
        cur = conn.execute(
            "INSERT INTO entities (type, name, aliases, description, attributes, first_chapter,"
            " first_volume, always_include, voice, origin, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                data.type,
                data.name,
                json.dumps(data.aliases, ensure_ascii=False),
                data.description,
                json.dumps(data.attributes, ensure_ascii=False),
                data.first_chapter,
                data.first_volume,
                data.always_include,
                data.voice.model_dump_json(),
                origin,
                now,
                now,
            ),
        )
        entity_id = cur.lastrowid
    return get_entity(slug, entity_id)


def update_entity(slug: str, entity_id: int, data: SeriesEntityUpdate) -> SeriesEntity:
    current = get_entity(slug, entity_id)
    merged = SeriesEntityCreate.model_validate(
        {**current.model_dump(), **data.model_dump(exclude_unset=True)}
    )
    with connect(slug) as conn:
        _check_names(conn, [merged.name, *merged.aliases], exclude_id=entity_id)
        conn.execute(
            "UPDATE entities SET type=?, name=?, aliases=?, description=?, attributes=?,"
            " first_chapter=?, first_volume=?, always_include=?, voice=?, updated_at=? WHERE id=?",
            (
                merged.type,
                merged.name,
                json.dumps(merged.aliases, ensure_ascii=False),
                merged.description,
                json.dumps(merged.attributes, ensure_ascii=False),
                merged.first_chapter,
                merged.first_volume,
                merged.always_include,
                merged.voice.model_dump_json(),
                now_iso(),
                entity_id,
            ),
        )
    return get_entity(slug, entity_id)


def delete_entity(slug: str, entity_id: int) -> None:
    get_entity(slug, entity_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM entities WHERE id = ?", (entity_id,))


# --- Overrides per volume -------------------------------------------------------


def _require_volume(slug: str, project_slug: str) -> list[str]:
    from app.series.store import get_series

    volumes = get_series(slug).volumes
    if project_slug not in volumes:
        raise not_found("series.volume_not_found", slug=project_slug)
    return volumes


def set_override(slug: str, entity_id: int, project_slug: str, data: OverrideInput) -> SeriesEntity:
    variants.refuse_series_write(project_slug)
    _require_volume(slug, project_slug)
    get_entity(slug, entity_id)
    with connect(slug) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO entity_overrides (entity_id, volume, description, attributes,"
            " updated_at) VALUES (?, ?, ?, ?, ?)",
            (
                entity_id,
                project_slug,
                data.description,
                json.dumps(data.attributes, ensure_ascii=False),
                now_iso(),
            ),
        )
    return get_entity(slug, entity_id)


def delete_override(slug: str, entity_id: int, project_slug: str) -> SeriesEntity:
    variants.refuse_series_write(project_slug)
    get_entity(slug, entity_id)
    with connect(slug) as conn:
        conn.execute(
            "DELETE FROM entity_overrides WHERE entity_id = ? AND volume = ?",
            (entity_id, project_slug),
        )
    return get_entity(slug, entity_id)


def add_note(project_slug: str, entity_id: int, note: str) -> None:
    """Appends a line to an entry's description as of this volume. Earlier volumes keep
    theirs: where they see the entry too, the volume gets its own override."""
    from app.series.store import find_series_of

    variants.refuse_series_write(project_slug)
    series = find_series_of(project_slug)
    if series is None:
        raise not_found("bible.entity_not_found", id=entity_id)
    seen = next((e for e in volume_entities(series.slug, project_slug) if e.id == entity_id), None)
    if seen is None:
        raise not_found("bible.entity_not_found", id=entity_id)
    description = f"{seen.description.rstrip()}\n{note}".strip()
    volume = series.volumes.index(project_slug) + 1
    if seen.override_from is None and seen.first_volume == volume:
        update_entity(series.slug, entity_id, SeriesEntityUpdate(description=description))
        return
    applied = next((o for o in seen.overrides if o.volume == seen.override_from), None)
    override = OverrideInput(
        description=description, attributes=applied.attributes if applied else {}
    )
    set_override(series.slug, entity_id, project_slug, override)


def forget_volume(slug: str, project_slug: str) -> None:
    with connect(slug) as conn:
        conn.execute("DELETE FROM entity_overrides WHERE volume = ?", (project_slug,))


# --- View of a volume -------------------------------------------------------------


def as_seen(entity: SeriesEntity, volumes: list[str], project_slug: str) -> VolumeEntity:
    """An entity with the override that applies at a volume."""
    position = {v: i for i, v in enumerate(volumes)}
    number = position[project_slug]
    applicable = [o for o in entity.overrides if position.get(o.volume, 10**6) <= number]
    latest = max(applicable, key=lambda o: position[o.volume], default=None)
    data = entity.model_dump()
    data["base_description"] = entity.description
    if latest is not None:
        data["description"] = latest.description
        data["attributes"] = {**entity.attributes, **latest.attributes}
        data["override_from"] = latest.volume
    return VolumeEntity.model_validate(data)


def volume_entities(slug: str, project_slug: str) -> list[VolumeEntity]:
    """Entities visible in a volume, with the override that applies at that volume."""
    book = projects.book_of(project_slug)
    volumes = _require_volume(slug, book)
    number = volumes.index(book) + 1
    entries = variants.seen_entries(project_slug, list_entities(slug))
    return [as_seen(e, volumes, book) for e in entries if e.first_volume <= number]


def for_project(project_slug: str) -> list[VolumeEntity]:
    """Series entries a project sees; empty for standalone books."""
    from app.series.store import find_series_of

    series = find_series_of(project_slug)
    if series is None:
        return []
    return volume_entities(series.slug, project_slug)


def as_entities(entities: list[VolumeEntity]) -> list[Entity]:
    """As plain Bible entries for prompts (negative IDs so they never clash with the
    volume's own entries)."""
    return [
        Entity(
            id=-e.id,
            type=e.type,
            name=e.name,
            aliases=e.aliases,
            description=e.description,
            attributes=e.attributes,
            first_chapter=None,
            status="confirmed",
            always_include=e.always_include,
            voice=e.voice,
            created_at=e.created_at,
            updated_at=e.updated_at,
        )
        for e in entities
    ]


def series_names(project_slug: str) -> list[str]:
    """All names and aliases of the project's series Bible (also later volumes)."""
    from app.series.store import find_series_of

    series = find_series_of(project_slug)
    if series is None:
        return []
    names: list[str] = []
    for entity in variants.seen_entries(project_slug, list_entities(series.slug)):
        names.extend([entity.name, *entity.aliases])
    return names


# --- Promotion ----------------------------------------------------------------------


def _remap(project_slug: str, old_id: int, new_id: int) -> None:
    """What the volume stores for an entry follows it to the other Bible. The places are those
    `app.backup.series_ids` lists, and the glossary of its translation."""
    for feature in (relations, timeline, clarify, appendix, glossary):
        feature.remap(project_slug, old_id, new_id)


def promote(slug: str, project_slug: str, entity_id: int) -> SeriesEntity:
    """Move a confirmed entity of a volume's own Bible into the series Bible."""
    variants.refuse_series_write(project_slug)
    volumes = _require_volume(slug, project_slug)
    entity = volume_bible.get_entity(project_slug, entity_id)
    if entity.status != "confirmed":
        raise bad_request("series.promote_unconfirmed", name=entity.name)
    created = create_entity(
        slug,
        SeriesEntityCreate(
            type=entity.type,
            name=entity.name,
            aliases=entity.aliases,
            description=entity.description,
            attributes=entity.attributes,
            first_chapter=entity.first_chapter,
            first_volume=volumes.index(project_slug) + 1,
            always_include=entity.always_include,
            voice=entity.voice,
        ),
        origin=project_slug,
    )
    _remap(project_slug, entity_id, -created.id)
    volume_bible.delete_entity(project_slug, entity_id)
    return created


def promote_all(slug: str, project_slug: str, chapter: int | None = None) -> PromoteResult:
    """Promote all confirmed entries of a volume (optionally only those of one chapter).
    Names that already exist in the series Bible stay in the volume."""
    variants.refuse_series_write(project_slug)
    _require_volume(slug, project_slug)
    promoted: list[str] = []
    conflicts: list[str] = []
    for entity in volume_bible.list_entities(project_slug):
        if entity.status != "confirmed":
            continue
        if chapter is not None and entity.first_chapter != chapter:
            continue
        try:
            promote(slug, project_slug, entity.id)
            promoted.append(entity.name)
        except AppError as exc:
            if exc.status_code != 409:
                raise
            conflicts.append(entity.name)
    return PromoteResult(promoted=promoted, conflicts=conflicts)


def promote_chapter(project_slug: str, chapter: int) -> PromoteResult | None:
    """Called on chapter approval: the chapter's confirmed additions join the series.
    Those of a plot variant (M31) stay in its own Bible."""
    from app.series.store import find_series_of

    series = find_series_of(project_slug)
    if series is None or projects.is_variant(project_slug):
        return None
    return promote_all(series.slug, project_slug, chapter=chapter)


def as_own(e: VolumeEntity, project_slug: str) -> EntityCreate:
    """A series entry as an entry of the volume's own Bible."""
    return EntityCreate(
        type=e.type,
        name=e.name,
        aliases=e.aliases,
        description=e.description,
        attributes=e.attributes,
        first_chapter=e.first_chapter if e.origin == project_slug else None,
        always_include=e.always_include,
        voice=e.voice,
    )


def copy_to_project(entities: list[VolumeEntity], project_slug: str) -> None:
    """When a volume leaves the series it keeps the entries it could see."""
    for e in entities:
        try:
            created = volume_bible.create_entity(project_slug, as_own(e, project_slug))
            _remap(project_slug, -e.id, created.id)
        except AppError:
            log.info("Series entry %s already exists in %s", e.name, project_slug)
