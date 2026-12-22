"""Relationships in project.db. A pair has one entry per chapter at most; its state as of a
chapter is the latest entry up to there."""

from app.bible import store as bible
from app.bible.models import Entity, EntityType
from app.errors import bad_request, conflict
from app.projects.db import connect
from app.relations.models import Relation, RelationInput, RelationUpdate
from app.table import Table

_relations = Table(
    "relations", Relation, bool_fields=("proposed",), not_found_code="relations.not_found"
)


def entities(slug: str, type: EntityType) -> list[Entity]:
    """Entries of one type in the project's and the series Bible."""
    from app.generation.context import series_entities

    return [e for e in bible.list_entities(slug) + series_entities(slug) if e.type == type]


def pair(a_id: int, b_id: int) -> tuple[int, int]:
    return min(a_id, b_id), max(a_id, b_id)


def list_relations(slug: str) -> list[Relation]:
    """In book order. Entries of deleted characters are left out."""
    known = {e.id for e in entities(slug, "character")}
    rows = _relations.list(slug, order="chapter, id")
    return [r for r in rows if r.a_id in known and r.b_id in known]


def _check(slug: str, data: RelationInput, own_id: int | None = None) -> None:
    known = {e.id for e in entities(slug, "character")}
    if data.a_id == data.b_id or not {data.a_id, data.b_id} <= known:
        raise bad_request("relations.two_characters")
    for other in list_relations(slug):
        same = pair(other.a_id, other.b_id) == pair(data.a_id, data.b_id)
        if same and other.chapter == data.chapter and other.id != own_id:
            raise conflict("relations.exists", chapter=data.chapter)


def create(slug: str, data: RelationInput) -> Relation:
    _check(slug, data)
    return _relations.insert(slug, data.model_dump())


def update(slug: str, relation_id: int, data: RelationUpdate) -> Relation:
    current = _relations.get(slug, relation_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    merged = RelationInput.model_validate({**current.model_dump(), **changes})
    _check(slug, merged, own_id=relation_id)
    return _relations.update(slug, relation_id, changes)


def delete(slug: str, relation_id: int) -> None:
    _relations.delete(slug, relation_id)


def replace_proposals(slug: str, items: list[RelationInput], chapter: int | None = None) -> int:
    """Replaces the open proposals (of one chapter, else all) with `items`. An item that says
    nothing new about its pair is left out; what the author confirmed stays untouched."""
    with connect(slug) as conn:
        where, params = ("", ()) if chapter is None else (" AND chapter = ?", (chapter,))
        conn.execute(f"DELETE FROM relations WHERE proposed = 1{where}", params)
    known = list_relations(slug)
    added = 0
    for item in sorted(items, key=lambda i: i.chapter):
        key = pair(item.a_id, item.b_id)
        history = [r for r in known if pair(r.a_id, r.b_id) == key and r.chapter <= item.chapter]
        latest = max(history, key=lambda r: r.chapter, default=None)
        if latest and (latest.kind == item.kind or latest.chapter == item.chapter):
            continue
        if latest is None and item.kind == "ended":
            continue
        known.append(create(slug, item))
        added += 1
    return added


def forget_series(slug: str) -> None:
    """The volume left its series: entries that still point to the series Bible would show up
    at the wrong character in a later series, which starts its IDs from 1 again."""
    with connect(slug) as conn:
        conn.execute("DELETE FROM relations WHERE a_id < 0 OR b_id < 0")


def remap(slug: str, old_id: int, new_id: int) -> None:
    """A character moved to another Bible (series promotion or back) and has a new ID."""
    with connect(slug) as conn:
        for column in ("a_id", "b_id"):
            conn.execute(f"UPDATE relations SET {column} = ? WHERE {column} = ?", (new_id, old_id))
