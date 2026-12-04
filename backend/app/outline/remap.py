"""Moves the chapter numbers of plot threads and setups along when the outline is reordered.

`mapping` maps every old outline chapter number to its new number, or to None when the chapter
was deleted. Numbers outside the old outline (not in `mapping`) stay as they are."""

import json
import sqlite3

from app.clock import now_iso
from app.outline.models import THREAD_ORDER

Mapping = dict[int, int | None]


def _move(number: int | None, mapping: Mapping) -> int | None:
    if number is None or number not in mapping:
        return number
    return mapping[number]


def _remap_threads(conn: sqlite3.Connection, mapping: Mapping, now: str) -> None:
    rows = conn.execute(
        "SELECT id, events, planned_open_chapter, planned_resolve_chapter FROM plot_threads"
    ).fetchall()
    for row in rows:
        events = json.loads(row["events"] or "[]")
        moved = []
        for event in events:
            chapter = _move(event["chapter"], mapping)
            if chapter is not None:  # Events of a deleted chapter are dropped
                moved.append({**event, "chapter": chapter})
        moved.sort(key=lambda e: (e["chapter"], THREAD_ORDER[e["kind"]]))
        start = _move(row["planned_open_chapter"], mapping)
        end = _move(row["planned_resolve_chapter"], mapping)
        if start and end and end < start:
            end = None  # Keep outline.resolve_before_open valid: the resolve becomes flexible
        if (moved, start, end) == (
            events,
            row["planned_open_chapter"],
            row["planned_resolve_chapter"],
        ):
            continue
        conn.execute(
            "UPDATE plot_threads SET events = ?, planned_open_chapter = ?,"
            " planned_resolve_chapter = ?, updated_at = ? WHERE id = ?",
            (json.dumps(moved, ensure_ascii=False), start, end, now, row["id"]),
        )


def _remap_setups(conn: sqlite3.Connection, mapping: Mapping, now: str) -> None:
    rows = conn.execute(
        "SELECT id, planted_chapter, payoff_chapter, resolved_chapter FROM setups"
    ).fetchall()
    for row in rows:
        planted = _move(row["planted_chapter"], mapping)
        payoff = _move(row["payoff_chapter"], mapping)
        resolved = _move(row["resolved_chapter"], mapping)
        if planted and payoff and payoff < planted:
            payoff = None  # Keep outline.payoff_before_planted valid: the payoff becomes flexible
        old = (row["planted_chapter"], row["payoff_chapter"], row["resolved_chapter"])
        if (planted, payoff, resolved) == old:
            continue
        conn.execute(
            "UPDATE setups SET planted_chapter = ?, payoff_chapter = ?, resolved_chapter = ?,"
            " updated_at = ? WHERE id = ?",
            (planted, payoff, resolved, now, row["id"]),
        )


def remap_chapters(conn: sqlite3.Connection, mapping: Mapping) -> None:
    """Rewrites thread and setup chapter numbers in the caller's transaction."""
    if all(old == new for old, new in mapping.items()):
        return
    now = now_iso()
    _remap_threads(conn, mapping, now)
    _remap_setups(conn, mapping, now)


def build_mapping(old_numbers: list[int], sources: list[int | None]) -> Mapping:
    """Old number -> new position; `sources[i]` is the old number of new entry i+1 (None = new).
    A source that is unknown or used twice only counts once (its first position)."""
    known = set(old_numbers)
    mapping: Mapping = dict.fromkeys(old_numbers)
    seen: set[int] = set()
    for position, source in enumerate(sources, start=1):
        if source in known and source not in seen:
            mapping[source] = position
            seen.add(source)
    return mapping
