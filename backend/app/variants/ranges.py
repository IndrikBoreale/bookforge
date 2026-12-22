"""ID ranges of a book and its plot variants (M31): the same ID always means the same row, so
adopting a variant needs no ID mapping.

A new variant continues every AUTOINCREMENT table in a range of its own. Ranges are numbered
by the minute they were given out, not by a counter: a discarded variant that is restored from
its backup then never meets a range handed out in the meantime. A restored database gets a new
range too, because its old counters may lie behind rows that another version already holds."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.migrations import ID_RANGE, id_tables, last_id

_EPOCH = datetime(2026, 1, 1, tzinfo=UTC)


def next_range(databases: Iterable[Path]) -> int:
    """A range none of the databases uses."""
    used = 0
    for path in databases:
        if path.is_file():
            with closing(sqlite3.connect(path, timeout=30)) as conn:
                used = max(used, last_id(conn) // ID_RANGE)
    return max(int((datetime.now(UTC) - _EPOCH).total_seconds() // 60), used + 1)


def assign(conn: sqlite3.Connection, number: int) -> None:
    """New rows of every table get IDs from range `number` on."""
    conn.execute("DELETE FROM sqlite_sequence")
    conn.executemany(
        "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)",
        [(table, number * ID_RANGE) for table in id_tables(conn)],
    )
