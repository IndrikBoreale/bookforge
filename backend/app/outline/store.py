"""Outline, plot threads and setups in the project database (project.db).

The tables are created by the migrations in app/projects/db.py."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.clock import now_iso
from app.errors import bad_request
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
    ThreadInput,
    ThreadUpdate,
)
from app.outline.remap import build_mapping, remap_chapters
from app.projects import db as project_db
from app.projects import store as projects
from app.table import Table, Target
from app.variants import guards as variants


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
    rows = [
        (
            i,
            e.title.strip(),
            e.goal.strip(),
            e.events.strip(),
            e.pov.strip(),
            e.notes,
            e.target_words,
            int(e.pinned),
        )
        for i, e in enumerate(entries, start=1)
    ]
    with connect(slug) as conn:
        sources = [e.source for e in entries]
        remap = remap and any(s is not None for s in sources)
        _keep_shared(conn, slug, rows, sources if remap else None)
        if remap:
            old = [r["number"] for r in conn.execute("SELECT number FROM outline_entries")]
            remap_chapters(conn, build_mapping(old, sources))
        conn.execute("DELETE FROM outline_entries")
        conn.executemany(
            "INSERT INTO outline_entries"
            " (number, title, goal, events, pov, notes, target_words, pinned)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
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


def _keep_shared(
    conn: sqlite3.Connection, slug: str, rows: list[tuple], sources: list[int | None] | None
) -> None:
    """A variant keeps the entries before its branch as they are and in their place. Whether they
    are pinned does not matter: they stay anyway."""
    start = variants.first_open(slug)
    shared = conn.execute(
        "SELECT number, title, goal, events, pov, notes, target_words FROM outline_entries"
        " WHERE number < ? ORDER BY number",
        (start,),
    ).fetchall()
    for i, row in enumerate(shared):
        same = i < len(rows) and rows[i][: len(row)] == tuple(row)
        if not same or (sources and sources[i] != row["number"]):
            variants.require_open(slug, row["number"])


def get_entry(slug: str, number: int) -> OutlineEntry | None:
    with connect(slug) as conn:
        row = conn.execute("SELECT * FROM outline_entries WHERE number = ?", (number,)).fetchone()
    return OutlineEntry.model_validate(dict(row)) if row else None


# --- Plot threads ----------------------------------------------------------------
# `target`: the project's slug, or an open connection to do several steps in one transaction

threads = Table(
    "plot_threads",
    PlotThread,
    json_fields=("events",),
    bool_fields=("proposed", "tracked"),
    not_found_code="outline.thread_not_found",
    connect=connect,
)
setups = Table(
    "setups",
    Setup,
    bool_fields=("proposed",),
    not_found_code="outline.setup_not_found",
    connect=connect,
)


def _thread_values(data: ThreadInput) -> dict:
    ordered = sorted(data.events, key=lambda e: (e.chapter, THREAD_ORDER[e.kind]))
    return {
        **data.model_dump(),
        "title": data.title.strip(),
        "description": data.description.strip(),
        "events": [e.model_dump() for e in ordered],
    }


def list_threads(target: Target) -> list[PlotThread]:
    return threads.list(target)


def get_thread(target: Target, thread_id: int) -> PlotThread:
    return threads.get(target, thread_id)


def _check_thread_plan(data: ThreadInput) -> None:
    start, end = data.planned_open_chapter, data.planned_resolve_chapter
    if start and end and end < start:
        raise bad_request("outline.resolve_before_open")


def create_thread(target: Target, data: ThreadInput, *, tracked: bool = False) -> PlotThread:
    """`tracked`: read from the text of a chapter, not planned (outline/trim.py)."""
    _check_thread_plan(data)
    return threads.insert(target, {**_thread_values(data), "tracked": tracked})


def update_thread(target: Target, thread_id: int, data: ThreadUpdate) -> PlotThread:
    current = get_thread(target, thread_id)
    changes = data.model_dump(exclude_unset=True)
    # None clears the planned chapters (flexible); for the other fields it means "unchanged".
    nullable = {"planned_open_chapter", "planned_resolve_chapter"}
    changes = {k: v for k, v in changes.items() if v is not None or k in nullable}
    merged = ThreadInput.model_validate({**current.model_dump(), **changes})
    _check_thread_plan(merged)
    return threads.update(target, thread_id, _thread_values(merged))


def delete_thread(slug: str, thread_id: int) -> None:
    with connect(slug) as conn:
        threads.delete(conn, thread_id)
        conn.execute("UPDATE setups SET thread_id = NULL WHERE thread_id = ?", (thread_id,))


# --- Setups ----------------------------------------------------------------------


def _setup_values(data: SetupInput) -> dict:
    return {
        **data.model_dump(),
        "description": data.description.strip(),
        "payoff": data.payoff.strip(),
    }


def list_setups(target: Target) -> list[Setup]:
    return setups.list(target, order="coalesce(planted_chapter, 0), id")


def get_setup(target: Target, setup_id: int) -> Setup:
    return setups.get(target, setup_id)


def _check_setup(target: Target, data: SetupInput) -> None:
    if data.thread_id is not None:
        get_thread(target, data.thread_id)
    planted, payoff = data.planted_chapter, data.payoff_chapter
    if planted and payoff and payoff < planted:
        raise bad_request("outline.payoff_before_planted")


def create_setup(target: Target, data: SetupInput, *, tracked: bool = False) -> Setup:
    """`tracked`: read from the text of its chapter, not planned (outline/trim.py)."""
    _check_setup(target, data)
    return setups.insert(target, {**_setup_values(data), "tracked": int(tracked)})


def update_setup(target: Target, setup_id: int, data: SetupUpdate) -> Setup:
    current = get_setup(target, setup_id)
    # None is a valid value for the chapter fields, so only unset fields are kept.
    merged = SetupInput.model_validate(
        {**current.model_dump(), **data.model_dump(exclude_unset=True)}
    )
    _check_setup(target, merged)
    return setups.update(target, setup_id, _setup_values(merged))


def delete_setup(slug: str, setup_id: int) -> None:
    setups.delete(slug, setup_id)
