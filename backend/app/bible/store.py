"""Story Bible pro Projekt in data/projects/<slug>/project.db (SQLite)."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from app.bible.models import Entity, EntityCreate, EntityType, EntityUpdate
from app.errors import conflict, not_found
from app.projects.store import project_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    attributes TEXT NOT NULL DEFAULT '{}',
    first_chapter INTEGER,
    status TEXT NOT NULL DEFAULT 'confirmed',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(type);
"""


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(project_dir(slug) / "project.db")
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()


def _row_to_entity(row: sqlite3.Row) -> Entity:
    data = dict(row)
    data["aliases"] = json.loads(data["aliases"])
    data["attributes"] = json.loads(data["attributes"])
    return Entity.model_validate(data)


def _all(conn: sqlite3.Connection) -> list[Entity]:
    rows = conn.execute("SELECT * FROM entities ORDER BY type, name COLLATE NOCASE").fetchall()
    return [_row_to_entity(r) for r in rows]


def _check_names(conn: sqlite3.Connection, names: list[str], exclude_id: int | None) -> None:
    """Naming-Konsistenz: Name und Aliase müssen projektweit eindeutig sein."""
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


def delete_entity(slug: str, entity_id: int) -> None:
    get_entity(slug, entity_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM entities WHERE id = ?", (entity_id,))


def known_names(slug: str) -> list[str]:
    """Alle Namen und Aliase, z.B. für das Wörterbuch der Rechtschreibprüfung."""
    names: list[str] = []
    for entity in list_entities(slug):
        names.extend([entity.name, *entity.aliases])
    return sorted(set(names), key=str.casefold)
