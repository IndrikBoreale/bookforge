"""SQLite database per series: data/series/<slug>/series.db (series Bible, overrides,
volume summaries, shared translation glossary)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.migrations import load_migrations, migrate

# One file per step in app/migrations/series_db/; see app/migrations/__init__.py.
MIGRATIONS = load_migrations("series_db")


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    from app.series.store import series_dir

    conn = sqlite3.connect(series_dir(slug) / "series.db", timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        migrate(conn, MIGRATIONS)
        yield conn
        conn.commit()
    finally:
        conn.close()
