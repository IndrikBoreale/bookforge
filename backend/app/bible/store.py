"""Story Bible per project in data/projects/<slug>/project.db (SQLite)."""

import json
import sqlite3
from datetime import UTC, datetime

from app.bible.models import Entity, EntityCreate, EntityType, EntityUpdate
from app.errors import conflict, not_found
from app.projects.db import connect


def _row_to_entity(row: sqlite3.Row) -> Entity:
    data = dict(row)
    data["aliases"] = json.loads(data["aliases"])
    data["attributes"] = json.loads(data["attributes"])
    return Entity.model_validate(data)


def _all(conn: sqlite3.Connection) -> list[Entity]:
    rows = conn.execute("SELECT * FROM entities ORDER BY type, name COLLATE NOCASE").fetchall()
    return [_row_to_entity(r) for r in rows]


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


def get_entity(slug: str, entity_id: int) -> Entity:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM entities WHERE id = ?", (entity_id,)).fetchone()
    if row is None:
        raise not_found("bible.entity_not_found", id=entity_id)
    return _row_to_entity(row)


def create_entity(slug: str, data: EntityCreate) -> Entity:
    now = datetime.now(UTC).isoformat()
    _check_series_names(slug, [data.name, *data.aliases])
    with connect(slug) as conn:
        _check_names(conn, [data.name, *data.aliases], exclude_id=None)
        cur = conn.execute(
            "INSERT INTO entities (type, name, aliases, description, attributes,"
            " first_chapter, status, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                data.type,
                data.name,
                json.dumps(data.aliases, ensure_ascii=False),
                data.description,
                json.dumps(data.attributes, ensure_ascii=False),
                data.first_chapter,
                data.status,
                now,
                now,
            ),
        )
        entity_id = cur.lastrowid
    return get_entity(slug, entity_id)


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
        conn.execute(
            "UPDATE entities SET type=?, name=?, aliases=?, description=?, attributes=?,"
            " first_chapter=?, status=?, updated_at=? WHERE id=?",
            (
                merged.type,
                merged.name,
                json.dumps(merged.aliases, ensure_ascii=False),
                merged.description,
                json.dumps(merged.attributes, ensure_ascii=False),
                merged.first_chapter,
                merged.status,
                datetime.now(UTC).isoformat(),
                entity_id,
            ),
        )
    return get_entity(slug, entity_id)


def delete_entity(slug: str, entity_id: int, remember_rejection: bool = False) -> None:
    """Deletes an entry. With remember_rejection, a rejected suggestion is remembered
    so that Claude does not suggest it again."""
    entity = get_entity(slug, entity_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM entities WHERE id = ?", (entity_id,))
        if remember_rejection and entity.status == "proposed":
            conn.execute(
                "INSERT OR REPLACE INTO rejected_names (name_key, name, created_at)"
                " VALUES (?, ?, ?)",
                (entity.name.casefold(), entity.name, datetime.now(UTC).isoformat()),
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
