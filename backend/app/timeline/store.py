"""In-story timeline and per-chapter entity states in project.db.

The tables are created here (not in app.projects.db) so the feature stays self-contained.
A state row holds the *changes* of an entity during a chapter; empty fields mean
"unchanged". The state as of chapter N is the fold over all rows up to N.
"""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from app.bible import store as bible
from app.chapters import store as chapters
from app.errors import conflict, not_found
from app.projects.db import connect as project_connect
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

SCHEMA = """
CREATE TABLE IF NOT EXISTS chapter_timeline (
    chapter INTEGER PRIMARY KEY,
    time_anchor TEXT NOT NULL DEFAULT '',
    duration TEXT NOT NULL DEFAULT '',
    events TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'confirmed',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entity_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter INTEGER NOT NULL,
    entity_id INTEGER NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    condition TEXT NOT NULL DEFAULT '',
    knowledge TEXT NOT NULL DEFAULT '',
    possessions TEXT NOT NULL DEFAULT '',
    relationships TEXT NOT NULL DEFAULT '',
    special TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'confirmed',
    updated_at TEXT NOT NULL,
    UNIQUE (chapter, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_entity_states_entity ON entity_states(entity_id);
"""


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    with project_connect(slug) as conn:
        conn.executescript(SCHEMA)
        yield conn


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _entry(row: sqlite3.Row) -> TimelineEntry:
    data = dict(row)
    data["events"] = json.loads(data["events"])
    return TimelineEntry.model_validate(data)


def _state(row: sqlite3.Row) -> EntityState:
    return EntityState.model_validate(dict(row))


# --- Timeline -----------------------------------------------------------------------


def get_entry(slug: str, number: int) -> TimelineEntry | None:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM chapter_timeline WHERE chapter = ?", (number,)).fetchone()
    return _entry(row) if row else None


def set_entry(slug: str, number: int, data: TimelineUpdate) -> TimelineEntry:
    """Creates or updates the time anchor of a chapter. Without an explicit status,
    an edit by the author counts as confirmed."""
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
                _now(),
            ),
        )
    return get_entry(slug, number)


def delete_entry(slug: str, number: int) -> None:
    with connect(slug) as conn:
        conn.execute("DELETE FROM chapter_timeline WHERE chapter = ?", (number,))


# --- Entity states ------------------------------------------------------------------


def list_states(slug: str, chapter: int | None = None) -> list[EntityState]:
    """States of existing entities and chapters; rows of deleted ones are ignored."""
    entity_ids = {e.id for e in bible.list_entities(slug)}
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
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM entity_states WHERE id = ?", (state_id,)).fetchone()
    if row is None:
        raise not_found("timeline.state_not_found", id=state_id)
    return _state(row)


def create_state(slug: str, number: int, data: StateCreate) -> EntityState:
    chapters.get_chapter(slug, number)
    entity = bible.get_entity(slug, data.entity_id)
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
            (number, data.entity_id, *fields.values(), data.status, _now()),
        )
        state_id = cur.lastrowid
    return get_state(slug, state_id)


def update_state(slug: str, state_id: int, data: StateUpdate) -> EntityState:
    current = get_state(slug, state_id)
    merged = {**current.model_dump(), **data.model_dump(exclude_unset=True, exclude_none=True)}
    with connect(slug) as conn:
        conn.execute(
            "UPDATE entity_states SET location=?, condition=?, knowledge=?, possessions=?,"
            " relationships=?, special=?, status=?, updated_at=? WHERE id=?",
            (
                *(str(merged[f]).strip() for f in STATE_FIELDS),
                merged["status"],
                _now(),
                state_id,
            ),
        )
    return get_state(slug, state_id)


def delete_state(slug: str, state_id: int) -> None:
    get_state(slug, state_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM entity_states WHERE id = ?", (state_id,))


def replace_proposals(
    slug: str,
    number: int,
    entry: TimelineUpdate | None,
    states: dict[int, StateFields],
) -> None:
    """Stores Claude's proposals for a chapter. Old proposals of the chapter are replaced;
    anything the author already confirmed stays untouched."""
    now = _now()
    with connect(slug) as conn:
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
    chapters.get_chapter(slug, number)
    now = _now()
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
    entities = [EntityRef(id=e.id, type=e.type, name=e.name) for e in bible.list_entities(slug)]
    return TimelineOverview(chapters=result, entities=entities)


def state_as_of(slug: str, number: int) -> StateAsOf:
    """State of all entities at the end of chapter `number` (0 = before the first chapter)."""
    entities = {e.id: e for e in bible.list_entities(slug)}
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
    """Stores a proposed time anchor unless the author already confirmed one.
    Returns whether the entry was written."""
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
                _now(),
            ),
        )
    return True
