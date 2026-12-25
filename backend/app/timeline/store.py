"""In-story timeline and per-chapter entity states in project.db.

The tables are created by the migrations in app/projects/db.py.
A state row holds the *changes* of an entity during a chapter; empty fields mean
"unchanged". The state as of chapter N is the fold over all rows up to N.
`entity_id` is negative for an entry of the series Bible (`remap` follows its moves).
"""

import json
import sqlite3

from app.bible import store as bible
from app.chapters import store as chapters
from app.clock import now_iso
from app.db import row_to_dict
from app.errors import conflict, not_found
from app.hooks import on_chapter_deleted
from app.projects.db import connect
from app.table import Table, Target
from app.timeline.models import (
    STATE_FIELDS,
    ChapterTimeline,
    EntityRef,
    EntityState,
    MergedState,
    StateAsOf,
    StateCreate,
    StateFields,
    StateUpdate,
    TimelineEntry,
    TimelineOverview,
    TimelineUpdate,
)
from app.variants import guards as variants


def _entry(row: sqlite3.Row) -> TimelineEntry:
    return TimelineEntry.model_validate(row_to_dict(row, json_fields=("events",)))


_states = Table("entity_states", EntityState, not_found_code="timeline.state_not_found")
_state = _states.row


# --- Timeline -----------------------------------------------------------------------


def get_entry(slug: str, number: int) -> TimelineEntry | None:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM chapter_timeline WHERE chapter = ?", (number,)).fetchone()
    return _entry(row) if row else None


def set_entry(slug: str, number: int, data: TimelineUpdate) -> TimelineEntry:
    """Creates or updates the time anchor of a chapter. Without an explicit status,
    an edit by the author counts as confirmed."""
    variants.require_open(slug, number)
    chapters.get_chapter(slug, number)  # 404 for unknown chapters
    current = get_entry(slug, number)
    merged = {
        "time_anchor": "",
        "duration": "",
        "events": [],
        **(current.model_dump() if current else {}),
        **data.model_dump(exclude_unset=True, exclude_none=True),
    }
    if data.status is None:
        merged["status"] = "confirmed"
    with connect(slug) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO chapter_timeline"
            " (chapter, time_anchor, duration, events, status, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                number,
                merged["time_anchor"].strip(),
                merged["duration"].strip(),
                json.dumps(merged["events"], ensure_ascii=False),
                merged["status"],
                now_iso(),
            ),
        )
    return get_entry(slug, number)


def delete_entry(slug: str, number: int) -> None:
    variants.require_open(slug, number)
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapter_timeline WHERE chapter = ?", (number,))


# --- Entity states ------------------------------------------------------------------


def list_states(slug: str, chapter: int | None = None) -> list[EntityState]:
    """States of existing entities and chapters; rows of deleted ones are ignored."""
    entity_ids = {e.id for e in bible.visible_entities(slug)}
    chapter_numbers = {c.number for c in chapters.list_chapters(slug)}
    with connect(slug) as conn:
        if chapter is None:
            rows = conn.execute("SELECT * FROM entity_states ORDER BY chapter, id").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM entity_states WHERE chapter = ? ORDER BY id", (chapter,)
            ).fetchall()
    return [
        s for s in map(_state, rows) if s.entity_id in entity_ids and s.chapter in chapter_numbers
    ]


def get_state(slug: str, state_id: int) -> EntityState:
    return _states.get(slug, state_id)


def create_state(slug: str, number: int, data: StateCreate) -> EntityState:
    variants.require_open(slug, number)
    chapters.get_chapter(slug, number)
    entity = next((e for e in bible.visible_entities(slug) if e.id == data.entity_id), None)
    if entity is None:
        raise not_found("bible.entity_not_found", id=data.entity_id)
    fields = {f: getattr(data, f).strip() for f in STATE_FIELDS}
    with connect(slug) as conn:
        exists = conn.execute(
            "SELECT id FROM entity_states WHERE chapter = ? AND entity_id = ?",
            (number, data.entity_id),
        ).fetchone()
        if exists:
            raise conflict("timeline.state_exists", entity=entity.name, number=number)
        cur = conn.execute(
            "INSERT INTO entity_states (chapter, entity_id, location, condition, knowledge,"
            " possessions, relationships, special, status, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (number, data.entity_id, *fields.values(), data.status, now_iso()),
        )
        state_id = cur.lastrowid
    return get_state(slug, state_id)


def update_state(slug: str, state_id: int, data: StateUpdate) -> EntityState:
    current = get_state(slug, state_id)
    variants.require_open(slug, current.chapter)
    merged = {**current.model_dump(), **data.model_dump(exclude_unset=True, exclude_none=True)}
    changes = {f: str(merged[f]).strip() for f in STATE_FIELDS}
    return _states.update(slug, state_id, {**changes, "status": merged["status"]})


def delete_state(slug: str, state_id: int) -> None:
    variants.require_open(slug, get_state(slug, state_id).chapter)
    _states.delete(slug, state_id)


def remap(slug: str, old_id: int, new_id: int) -> None:
    """An entity moved to another Bible (series promotion or back) and has a new ID."""
    with connect(slug) as conn:
        conn.execute("UPDATE entity_states SET entity_id = ? WHERE entity_id = ?", (new_id, old_id))


def forget_series_states(slug: str) -> None:
    """Before a standalone book joins a series: states still pointing at entries of a former
    series would otherwise appear at whichever entry has that ID in the new one."""
    with connect(slug) as conn:
        conn.execute("DELETE FROM entity_states WHERE entity_id < 0")


@on_chapter_deleted
def delete_for_chapter(slug: str, number: int) -> None:
    """The time anchor and all states, confirmed ones too."""
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapter_timeline WHERE chapter = ?", (number,))
        conn.execute("DELETE FROM entity_states WHERE chapter = ?", (number,))


def replace_proposals(
    target: Target,
    number: int,
    entry: TimelineUpdate | None,
    states: dict[int, StateFields],
) -> None:
    """Stores Claude's proposals for a chapter. Old proposals of the chapter are replaced;
    anything the author already confirmed stays untouched."""
    now = now_iso()
    with _states.open(target) as conn:
        conn.execute(
            "DELETE FROM entity_states WHERE chapter = ? AND status = 'proposed'", (number,)
        )
        confirmed = {
            r["entity_id"]
            for r in conn.execute(
                "SELECT entity_id FROM entity_states WHERE chapter = ?", (number,)
            ).fetchall()
        }
        for entity_id, fields in states.items():
            values = [getattr(fields, f).strip() for f in STATE_FIELDS]
            if entity_id in confirmed or not any(values):
                continue
            conn.execute(
                "INSERT INTO entity_states (chapter, entity_id, location, condition, knowledge,"
                " possessions, relationships, special, status, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'proposed', ?)",
                (number, entity_id, *values, now),
            )
        if entry is not None:
            row = conn.execute(
                "SELECT status FROM chapter_timeline WHERE chapter = ?", (number,)
            ).fetchone()
            if row is None or row["status"] == "proposed":
                conn.execute(
                    "INSERT OR REPLACE INTO chapter_timeline"
                    " (chapter, time_anchor, duration, events, status, updated_at)"
                    " VALUES (?, ?, ?, ?, 'proposed', ?)",
                    (
                        number,
                        (entry.time_anchor or "").strip(),
                        (entry.duration or "").strip(),
                        json.dumps(entry.events or [], ensure_ascii=False),
                        now,
                    ),
                )


def confirm_chapter(slug: str, number: int) -> None:
    variants.require_open(slug, number)
    chapters.get_chapter(slug, number)
    now = now_iso()
    with connect(slug) as conn:
        conn.execute(
            "UPDATE entity_states SET status = 'confirmed', updated_at = ?"
            " WHERE chapter = ? AND status = 'proposed'",
            (now, number),
        )
        conn.execute(
            "UPDATE chapter_timeline SET status = 'confirmed', updated_at = ?"
            " WHERE chapter = ? AND status = 'proposed'",
            (now, number),
        )


# --- Views --------------------------------------------------------------------------


def overview(slug: str) -> TimelineOverview:
    states = list_states(slug)
    with connect(slug) as conn:
        entries = {
            r["chapter"]: _entry(r)
            for r in conn.execute("SELECT * FROM chapter_timeline").fetchall()
        }
    result = []
    for chapter in chapters.list_chapters(slug):
        result.append(
            ChapterTimeline(
                number=chapter.number,
                title=chapter.title,
                chapter_status=chapter.status,
                timeline=entries.get(chapter.number),
                states=[s for s in states if s.chapter == chapter.number],
            )
        )
    entities = [EntityRef(id=e.id, type=e.type, name=e.name) for e in bible.visible_entities(slug)]
    return TimelineOverview(chapters=result, entities=entities)


def state_as_of(slug: str, number: int) -> StateAsOf:
    """State of all entities at the end of chapter `number` (0 = before the first chapter)."""
    entities = {e.id: e for e in bible.visible_entities(slug)}
    merged: dict[int, MergedState] = {}
    for state in list_states(slug):
        if state.chapter > number:
            continue
        entity = entities[state.entity_id]
        current = merged.setdefault(
            state.entity_id, MergedState(entity_id=entity.id, name=entity.name, type=entity.type)
        )
        for field in STATE_FIELDS:
            value = getattr(state, field)
            if value:
                setattr(current, field, value)
                current.since[field] = state.chapter
    anchor = ""
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT time_anchor FROM chapter_timeline WHERE chapter <= ? AND time_anchor != ''"
            " ORDER BY chapter DESC LIMIT 1",
            (number,),
        ).fetchone()
    if row:
        anchor = row["time_anchor"]
    states = sorted(merged.values(), key=lambda s: (s.type, s.name.casefold()))
    return StateAsOf(chapter=number, time_anchor=anchor, states=states)


def recent_entries(slug: str, before: int, limit: int = 5) -> list[TimelineEntry]:
    """The last time anchors before a chapter, oldest first."""
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT * FROM chapter_timeline WHERE chapter < ? ORDER BY chapter DESC LIMIT ?",
            (before, limit),
        ).fetchall()
    numbers = {c.number for c in chapters.list_chapters(slug)}
    return [_entry(r) for r in reversed(rows) if r["chapter"] in numbers]


def propose_entry(slug: str, number: int, entry: TimelineUpdate) -> bool:
    """Stores a proposed time anchor unless the author already confirmed one or the chapter
    is shared with the original of a variant. Returns whether the entry was written."""
    if number < variants.first_open(slug):
        return False
    with connect(slug) as conn:
        row = conn.execute(
            "SELECT status FROM chapter_timeline WHERE chapter = ?", (number,)
        ).fetchone()
        if row is not None and row["status"] != "proposed":
            return False
        conn.execute(
            "INSERT OR REPLACE INTO chapter_timeline"
            " (chapter, time_anchor, duration, events, status, updated_at)"
            " VALUES (?, ?, ?, ?, 'proposed', ?)",
            (
                number,
                (entry.time_anchor or "").strip(),
                (entry.duration or "").strip(),
                json.dumps(entry.events or [], ensure_ascii=False),
                now_iso(),
            ),
        )
    return True
