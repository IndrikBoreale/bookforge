"""Reader personas in project.db (table `beta_personas`, see the M21 migration)."""

import json
import sqlite3
from datetime import UTC, datetime

from app.beta_readers.models import (
    MAX_PERSONAS,
    Persona,
    PersonaCreate,
    PersonaFields,
    PersonaUpdate,
)
from app.db import row_to_dict
from app.errors import conflict, not_found
from app.projects.db import connect

_COLUMNS = (
    "name",
    "portrait",
    "age_group",
    "reading_habits",
    "genre_expectations",
    "focus",
    "pet_peeves",
    "patience",
    "active",
)


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _persona(row: sqlite3.Row) -> Persona:
    return Persona.model_validate(
        row_to_dict(row, json_fields=("focus", "pet_peeves"), bool_fields=("active",))
    )


def _values(data: dict) -> tuple:
    return (
        data["name"],
        data["portrait"],
        data["age_group"],
        data["reading_habits"],
        data["genre_expectations"],
        json.dumps(data["focus"], ensure_ascii=False),
        json.dumps(data["pet_peeves"], ensure_ascii=False),
        data["patience"],
        int(data["active"]),
    )


def _insert(conn: sqlite3.Connection, data: PersonaCreate) -> int:
    now = _now()
    cur = conn.execute(
        f"INSERT INTO beta_personas ({', '.join(_COLUMNS)}, created_at, updated_at)"
        f" VALUES ({', '.join('?' * len(_COLUMNS))}, ?, ?)",
        (*_values(data.model_dump()), now, now),
    )
    return cur.lastrowid


def _count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM beta_personas").fetchone()[0]


def list_personas(slug: str) -> list[Persona]:
    with connect(slug) as conn:
        rows = conn.execute("SELECT * FROM beta_personas ORDER BY id").fetchall()
    return [_persona(r) for r in rows]


def get_persona(slug: str, persona_id: int) -> Persona:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM beta_personas WHERE id = ?", (persona_id,)).fetchone()
    if row is None:
        raise not_found("beta.persona_not_found", id=persona_id)
    return _persona(row)


def create_persona(slug: str, data: PersonaCreate) -> Persona:
    with connect(slug) as conn:
        if _count(conn) >= MAX_PERSONAS:
            raise conflict("beta.too_many_personas", max=MAX_PERSONAS)
        persona_id = _insert(conn, data)
    return get_persona(slug, persona_id)


def update_persona(slug: str, persona_id: int, data: PersonaUpdate) -> Persona:
    current = get_persona(slug, persona_id)
    merged = {**current.model_dump(), **data.model_dump(exclude_unset=True, exclude_none=True)}
    assignments = ", ".join(f"{c} = ?" for c in _COLUMNS)
    with connect(slug) as conn:
        conn.execute(
            f"UPDATE beta_personas SET {assignments}, updated_at = ? WHERE id = ?",
            (*_values(merged), _now(), persona_id),
        )
    return get_persona(slug, persona_id)


def delete_persona(slug: str, persona_id: int) -> None:
    get_persona(slug, persona_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM beta_personas WHERE id = ?", (persona_id,))


def store_suggestions(slug: str, personas: list[PersonaFields], replace: bool) -> list[Persona]:
    """Saves suggested personas (active), replacing the current ones if asked.
    Without replace, the total stays within MAX_PERSONAS."""
    with connect(slug) as conn:
        if replace:
            conn.execute("DELETE FROM beta_personas")
        elif _count(conn) + len(personas) > MAX_PERSONAS:
            raise conflict("beta.too_many_personas", max=MAX_PERSONAS)
        for persona in personas:
            _insert(conn, PersonaCreate(**persona.model_dump()))
    return list_personas(slug)
