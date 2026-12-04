"""Outline, plot threads and setups in the project database (project.db).

The tables are created by the migrations in app/projects/db.py."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.clock import now_iso
from app.db import row_to_dict
from app.errors import bad_request, not_found
from app.outline.length import plan_report
from app.outline.models import (
    THREAD_ORDER,
    Outline,
    OutlineEntry,
    OutlineEntryInput,
    PlotThread,
    Setup,
    SetupInput,
    SetupUpdate,
    ThreadEvent,
    ThreadInput,
    ThreadUpdate,
)
from app.outline.remap import build_mapping, remap_chapters
from app.projects import db as project_db
from app.projects import store as projects


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    projects.get_project(slug)  # 404 for unknown projects
    with project_db.connect(slug) as conn:
        yield conn


# --- Outline ---------------------------------------------------------------------


def _meta(conn: sqlite3.Connection) -> dict[str, str | None]:
    return {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM outline_meta")}


def get_outline(slug: str) -> Outline:
    with connect(slug) as conn:
        rows = conn.execute("SELECT * FROM outline_entries ORDER BY number").fetchall()
        meta = _meta(conn)
    target = meta.get("target_chapters")
    entries = [OutlineEntry.model_validate(dict(r)) for r in rows]
    return Outline(
        entries=entries,
        target_chapters=int(target) if target else None,
        generated_at=meta.get("generated_at"),
        updated_at=meta.get("updated_at"),
        length=plan_report([e.target_words for e in entries], projects.get_project(slug)),
    )


def save_outline(
    slug: str,
    entries: list[OutlineEntryInput],
    target_chapters: int | None = None,
    generated: bool = False,
    remap: bool = False,
) -> Outline:
    """Replaces the whole outline. Order of the list = chapter numbers.

    With `remap`, thread and setup chapter numbers follow the entries' `source` numbers
    (skipped when no entry has a source, e.g. a client that does not send them)."""
    now = now_iso()
    with connect(slug) as conn:
        sources = [e.source for e in entries]
        if remap and any(s is not None for s in sources):
            old = [r["number"] for r in conn.execute("SELECT number FROM outline_entries")]
            remap_chapters(conn, build_mapping(old, sources))
        conn.execute("DELETE FROM outline_entries")
        conn.executemany(
            "INSERT INTO outline_entries"
            " (number, title, goal, events, pov, notes, target_words)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    i,
                    e.title.strip(),
                    e.goal.strip(),
                    e.events.strip(),
                    e.pov.strip(),
                    e.notes,
                    e.target_words,
                )
                for i, e in enumerate(entries, start=1)
            ],
        )
        values = {"updated_at": now, "target_chapters": target_chapters}
        if generated:
            values["generated_at"] = now
        for key, value in values.items():
            conn.execute(
                "INSERT OR REPLACE INTO outline_meta (key, value) VALUES (?, ?)",
                (key, None if value is None else str(value)),
            )
    return get_outline(slug)


def get_entry(slug: str, number: int) -> OutlineEntry | None:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM outline_entries WHERE number = ?", (number,)).fetchone()
    return OutlineEntry.model_validate(dict(row)) if row else None


# --- Plot threads ----------------------------------------------------------------


def _thread(row: sqlite3.Row) -> PlotThread:
    data = row_to_dict(row, json_fields=("events",), bool_fields=("proposed",))
    return PlotThread.model_validate(data)


def _events_json(events: list[ThreadEvent]) -> str:
    ordered = sorted(events, key=lambda e: (e.chapter, THREAD_ORDER[e.kind]))
    return json.dumps([e.model_dump() for e in ordered], ensure_ascii=False)


def list_threads(slug: str) -> list[PlotThread]:
    with connect(slug) as conn:
        rows = conn.execute("SELECT * FROM plot_threads ORDER BY id").fetchall()
    return [_thread(r) for r in rows]


def get_thread(slug: str, thread_id: int) -> PlotThread:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM plot_threads WHERE id = ?", (thread_id,)).fetchone()
    if row is None:
        raise not_found("outline.thread_not_found", id=thread_id)
    return _thread(row)


def _check_thread_plan(data: ThreadInput) -> None:
    start, end = data.planned_open_chapter, data.planned_resolve_chapter
    if start and end and end < start:
        raise bad_request("outline.resolve_before_open")


def create_thread(slug: str, data: ThreadInput) -> PlotThread:
    _check_thread_plan(data)
    now = now_iso()
    with connect(slug) as conn:
        cur = conn.execute(
            "INSERT INTO plot_threads (title, description, status, events,"
            " planned_open_chapter, planned_resolve_chapter, proposed, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                data.title.strip(),
                data.description.strip(),
                data.status,
                _events_json(data.events),
                data.planned_open_chapter,
                data.planned_resolve_chapter,
                int(data.proposed),
                now,
                now,
            ),
        )
        thread_id = cur.lastrowid
    return get_thread(slug, thread_id)


def update_thread(slug: str, thread_id: int, data: ThreadUpdate) -> PlotThread:
    current = get_thread(slug, thread_id)
    changes = data.model_dump(exclude_unset=True)
    # None clears the planned chapters (flexible); for the other fields it means "unchanged".
    nullable = {"planned_open_chapter", "planned_resolve_chapter"}
    changes = {k: v for k, v in changes.items() if v is not None or k in nullable}
    merged = ThreadInput.model_validate({**current.model_dump(), **changes})
    _check_thread_plan(merged)
    with connect(slug) as conn:
        conn.execute(
            "UPDATE plot_threads SET title=?, description=?, status=?, events=?,"
            " planned_open_chapter=?, planned_resolve_chapter=?, proposed=?,"
            " updated_at=? WHERE id=?",
            (
                merged.title.strip(),
                merged.description.strip(),
                merged.status,
                _events_json(merged.events),
                merged.planned_open_chapter,
                merged.planned_resolve_chapter,
                int(merged.proposed),
                now_iso(),
                thread_id,
            ),
        )
    return get_thread(slug, thread_id)


def delete_thread(slug: str, thread_id: int) -> None:
    get_thread(slug, thread_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM plot_threads WHERE id = ?", (thread_id,))
        conn.execute("UPDATE setups SET thread_id = NULL WHERE thread_id = ?", (thread_id,))


# --- Setups ----------------------------------------------------------------------

_SETUP_FIELDS = (
    "description",
    "payoff",
    "planted_chapter",
    "payoff_chapter",
    "status",
    "resolved_chapter",
    "thread_id",
    "proposed",
)


def _setup(row: sqlite3.Row) -> Setup:
    data = dict(row)
    data["proposed"] = bool(data["proposed"])
    return Setup.model_validate(data)


def _setup_values(data: SetupInput) -> tuple:
    values = data.model_dump()
    values["description"] = values["description"].strip()
    values["payoff"] = values["payoff"].strip()
    values["proposed"] = int(values["proposed"])
    return tuple(values[f] for f in _SETUP_FIELDS)


def list_setups(slug: str) -> list[Setup]:
    with connect(slug) as conn:
        rows = conn.execute(
            "SELECT * FROM setups ORDER BY coalesce(planted_chapter, 0), id"
        ).fetchall()
    return [_setup(r) for r in rows]


def get_setup(slug: str, setup_id: int) -> Setup:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM setups WHERE id = ?", (setup_id,)).fetchone()
    if row is None:
        raise not_found("outline.setup_not_found", id=setup_id)
    return _setup(row)


def _check_setup(slug: str, data: SetupInput) -> None:
    if data.thread_id is not None:
        get_thread(slug, data.thread_id)
    planted, payoff = data.planted_chapter, data.payoff_chapter
    if planted and payoff and payoff < planted:
        raise bad_request("outline.payoff_before_planted")


def create_setup(slug: str, data: SetupInput) -> Setup:
    _check_setup(slug, data)
    now = now_iso()
    with connect(slug) as conn:
        cur = conn.execute(
            f"INSERT INTO setups ({', '.join(_SETUP_FIELDS)}, created_at, updated_at)"
            f" VALUES ({', '.join('?' * (len(_SETUP_FIELDS) + 2))})",
            (*_setup_values(data), now, now),
        )
        setup_id = cur.lastrowid
    return get_setup(slug, setup_id)


def update_setup(slug: str, setup_id: int, data: SetupUpdate) -> Setup:
    current = get_setup(slug, setup_id)
    # None is a valid value for the chapter fields, so only unset fields are kept.
    merged = SetupInput.model_validate(
        {**current.model_dump(), **data.model_dump(exclude_unset=True)}
    )
    _check_setup(slug, merged)
    sets = ", ".join(f"{f} = ?" for f in _SETUP_FIELDS)
    with connect(slug) as conn:
        conn.execute(
            f"UPDATE setups SET {sets}, updated_at = ? WHERE id = ?",
            (*_setup_values(merged), now_iso(), setup_id),
        )
    return get_setup(slug, setup_id)


def delete_setup(slug: str, setup_id: int) -> None:
    get_setup(slug, setup_id)
    with connect(slug) as conn:
        conn.execute("DELETE FROM setups WHERE id = ?", (setup_id,))
