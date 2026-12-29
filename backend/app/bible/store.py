"""Story Bible per project in data/projects/<slug>/project.db (SQLite)."""

import sqlite3

from app.bible.models import Entity, EntityCreate, EntityType, EntityUpdate
from app.clock import now_iso
from app.errors import conflict
from app.projects.db import connect
from app.table import Table

entities = Table(
    "entities",
    Entity,
    json_fields=("aliases", "attributes", "voice"),
    bool_fields=("always_include",),
    not_found_code="bible.entity_not_found",
)


def _all(conn: sqlite3.Connection) -> list[Entity]:
    return entities.list(conn, order="type, name COLLATE NOCASE")


def _check_names(conn: sqlite3.Connection, names: list[str], exclude_id: int | None) -> None:
    """Naming consistency: names and aliases must be unique across the project."""
    wanted = {n.casefold(): n for n in names}
    for entity in _all(conn):
        if entity.id == exclude_id:
            continue
        for existing in [entity.name, *entity.aliases]:
            if existing.casefold() in wanted:
                raise conflict(
                    "bible.name_conflict",
                    name=wanted[existing.casefold()],
                    entity=entity.name,
                    entity_id=entity.id,
                )


def _check_series_names(slug: str, names: list[str]) -> None:
    """M18: names of a volume must not clash with the series Bible either."""
    from app.series.bible import series_names

    taken = {n.casefold(): n for n in series_names(slug)}
    for name in names:
        if name.casefold() in taken:
            raise conflict("series.name_conflict", name=name, entity=taken[name.casefold()])


def list_entities(slug: str, type: EntityType | None = None) -> list[Entity]:
    with connect(slug) as conn:
        entities = _all(conn)
    return [e for e in entities if type is None or e.type == type]


def visible_entities(slug: str, type: EntityType | None = None) -> list[Entity]:
    """The project's own entries plus the series entries it sees (negative IDs). For
    everything that reads the Bible; editing and proposals work on `list_entities`."""
    from app.generation.context import series_entities

    series = [e for e in series_entities(slug) if type is None or e.type == type]
    return list_entities(slug, type) + series


def get_entity(slug: str, entity_id: int) -> Entity:
    return entities.get(slug, entity_id)


def create_entity(slug: str, data: EntityCreate) -> Entity:
    _check_series_names(slug, [data.name, *data.aliases])
    return add_entity(slug, data)


def add_entity(slug: str, data: EntityCreate) -> Entity:
    """Also with a name of the series Bible: for a volume that is about to leave the series."""
    with connect(slug) as conn:
        _check_names(conn, [data.name, *data.aliases], exclude_id=None)
        return entities.insert(conn, data.model_dump())


def update_entity(slug: str, entity_id: int, data: EntityUpdate) -> Entity:
    current = get_entity(slug, entity_id)
    merged = EntityCreate.model_validate(
        {**current.model_dump(), **data.model_dump(exclude_unset=True)}
    )
    known = {n.casefold() for n in [current.name, *current.aliases]}
    _check_series_names(
        slug, [n for n in [merged.name, *merged.aliases] if n.casefold() not in known]
    )
    with connect(slug) as conn:
        _check_names(conn, [merged.name, *merged.aliases], exclude_id=entity_id)
        return entities.update(conn, entity_id, merged.model_dump())


def delete_entity(slug: str, entity_id: int, remember_rejection: bool = False) -> None:
    """Deletes an entry. With remember_rejection, a rejected suggestion is remembered
    so that Claude does not suggest it again."""
    entity = get_entity(slug, entity_id)
    with connect(slug) as conn:
        remove(conn, entity, remember_rejection)


def remove(conn: sqlite3.Connection, entity: Entity, remember_rejection: bool) -> None:
    """`delete_entity` in an open transaction."""
    conn.execute("DELETE FROM entities WHERE id = ?", (entity.id,))
    if remember_rejection and entity.status == "proposed":
        conn.execute(
            "INSERT OR REPLACE INTO rejected_names (name_key, name, created_at) VALUES (?, ?, ?)",
            (entity.name.casefold(), entity.name, now_iso()),
        )


def rejected_names(slug: str) -> set[str]:
    with connect(slug) as conn:
        rows = conn.execute("SELECT name_key FROM rejected_names").fetchall()
    return {r["name_key"] for r in rows}


def known_names(slug: str) -> list[str]:
    """All names and aliases, e.g. for the spell check dictionary."""
    names: list[str] = []
    for entity in list_entities(slug):
        names.extend([entity.name, *entity.aliases])
    from app.series.bible import series_names

    names.extend(series_names(slug))
    return sorted(set(names), key=str.casefold)
