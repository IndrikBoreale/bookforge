"""SQLite database per series: data/series/<slug>/series.db (series Bible, overrides,
volume summaries, shared translation glossary)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.db import open_sqlite
from app.migrations import load_migrations

# One file per step in app/migrations/series_db/; see app/migrations/__init__.py.
MIGRATIONS = load_migrations("series_db")


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    from app.series import order
    from app.series.store import series_dir

    with open_sqlite(series_dir(slug) / "series.db", MIGRATIONS) as conn:
        order.settle(conn, slug)
        yield conn
