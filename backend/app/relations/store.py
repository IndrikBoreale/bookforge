"""Relationships in project.db. A pair has one entry per chapter at most; its state as of a
chapter is the latest entry up to there."""

import json
import sqlite3
from collections.abc import Iterable

from app.bible import store as bible
from app.bible.models import Entity, EntityType
from app.errors import bad_request, conflict
from app.projects.db import connect
from app.relations.models import Relation, RelationInput, RelationUpdate
from app.table import Table, Target
from app.variants import guards as variants

_relations = Table(
    "relations", Relation, bool_fields=("proposed",), not_found_code="relations.not_found"
)


def entities(slug: str, type: EntityType) -> list[Entity]:
    """Entries of one type in the project's and the series Bible."""
    return bible.visible_entities(slug, type)


def pair(a_id: int, b_id: int) -> tuple[int, int]:
    return min(a_id, b_id), max(a_id, b_id)


def list_relations(slug: str) -> list[Relation]:
    """In book order. Entries of deleted characters are left out."""
    return _between(slug, _people(slug))


def _people(slug: str) -> set[int]:
    return {e.id for e in entities(slug, "character")}


def _between(target: Target, people: set[int]) -> list[Relation]:
    rows = _relations.list(target, order="chapter, id")
    return [r for r in rows if r.a_id in people and r.b_id in people]


def _check(slug: str, data: RelationInput, own_id: int | None = None) -> None:
    known = _people(slug)
    if data.a_id == data.b_id or not {data.a_id, data.b_id} <= known:
        raise bad_request("relations.two_characters")
    for other in list_relations(slug):
        same = pair(other.a_id, other.b_id) == pair(data.a_id, data.b_id)
        if same and other.chapter == data.chapter and other.id != own_id:
            raise conflict("relations.exists", chapter=data.chapter)


def create(slug: str, data: RelationInput) -> Relation:
    variants.require_open(slug, data.chapter)
    _check(slug, data)
    return _relations.insert(slug, data.model_dump())


def update(slug: str, relation_id: int, data: RelationUpdate) -> Relation:
    current = _relations.get(slug, relation_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    merged = RelationInput.model_validate({**current.model_dump(), **changes})
    variants.require_open(slug, current.chapter, merged.chapter)
    _check(slug, merged, own_id=relation_id)
    return _relations.update(slug, relation_id, changes)


def delete(slug: str, relation_id: int) -> None:
    variants.require_open(slug, _relations.get(slug, relation_id).chapter)
    _relations.delete(slug, relation_id)


def replace_proposals(
    slug: str,
    items: list[RelationInput],
    chapter: int | None = None,
    conn: sqlite3.Connection | None = None,
    keep: Iterable[int] = (),
) -> int:
    """Replaces the open proposals (of one chapter, else all but those of the chapters `keep`)
    with `items`. An item that says nothing new about its pair is left out; what the author
    confirmed stays untouched, and so do the chapters a variant shares with its original. All in
    one transaction, `conn` if given."""
    start, people = variants.first_open(slug), _people(slug)
    added = 0
    with _relations.open(conn or slug) as conn:
        conn.execute(
            "DELETE FROM relations WHERE proposed = 1 AND chapter >= ?"
            " AND chapter = coalesce(?, chapter)"
            " AND chapter NOT IN (SELECT value FROM json_each(?))",
            (start, chapter, json.dumps(list(keep))),
        )
        known = _between(conn, people)
        for item in sorted(items, key=lambda i: i.chapter):
            if item.chapter < start or not {item.a_id, item.b_id} <= people:
                continue
            key = pair(item.a_id, item.b_id)
            history = [
                r for r in known if pair(r.a_id, r.b_id) == key and r.chapter <= item.chapter
            ]
            latest = max(history, key=lambda r: r.chapter, default=None)
            if latest and (latest.kind == item.kind or latest.chapter == item.chapter):
                continue
            if latest is None and item.kind == "ended":
                continue
            known.append(_relations.insert(conn, item.model_dump()))
            added += 1
    return added


def forget_series(slug: str) -> None:
    """Before a standalone book joins a series: entries still pointing at characters of a former
    series would otherwise appear at whichever character has that ID in the new one."""
    with connect(slug) as conn:
        conn.execute("DELETE FROM relations WHERE a_id < 0 OR b_id < 0")


def remap(slug: str, old_id: int, new_id: int) -> None:
    """A character moved to another Bible (series promotion or back) and has a new ID."""
    with connect(slug) as conn:
        for column in ("a_id", "b_id"):
            conn.execute(f"UPDATE relations SET {column} = ? WHERE {column} = ?", (new_id, old_id))
