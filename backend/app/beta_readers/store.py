"""Reader personas in project.db (table `beta_personas`, see the M21 migration)."""

import sqlite3

from app.beta_readers.models import (
    MAX_PERSONAS,
    Persona,
    PersonaCreate,
    PersonaFields,
    PersonaUpdate,
)
from app.errors import conflict
from app.projects.db import connect
from app.table import Table

_personas = Table(
    "beta_personas",
    Persona,
    json_fields=("focus", "pet_peeves"),
    bool_fields=("active",),
    not_found_code="beta.persona_not_found",
)


def _count(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT COUNT(*) FROM beta_personas").fetchone()[0]


def list_personas(slug: str) -> list[Persona]:
    return _personas.list(slug)


def get_persona(slug: str, persona_id: int) -> Persona:
    return _personas.get(slug, persona_id)


def create_persona(slug: str, data: PersonaCreate) -> Persona:
    with connect(slug) as conn:
        if _count(conn) >= MAX_PERSONAS:
            raise conflict("beta.too_many_personas", max=MAX_PERSONAS)
        return _personas.insert(conn, data.model_dump())


def update_persona(slug: str, persona_id: int, data: PersonaUpdate) -> Persona:
    return _personas.update(
        slug, persona_id, data.model_dump(exclude_unset=True, exclude_none=True)
    )


def delete_persona(slug: str, persona_id: int) -> None:
    _personas.delete(slug, persona_id)


def store_suggestions(slug: str, personas: list[PersonaFields], replace: bool) -> list[Persona]:
    """Saves suggested personas (active), replacing the current ones if asked.
    Without replace, the total stays within MAX_PERSONAS."""
    with connect(slug) as conn:
        if replace:
            conn.execute("DELETE FROM beta_personas")
        elif _count(conn) + len(personas) > MAX_PERSONAS:
            raise conflict("beta.too_many_personas", max=MAX_PERSONAS)
        for persona in personas:
            _personas.insert(conn, PersonaCreate(**persona.model_dump()).model_dump())
    return list_personas(slug)
