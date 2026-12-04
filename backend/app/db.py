"""Global SQLite database data/global.db (library, passages, rules, sync)."""

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

from app.config import get_settings
from app.migrations import load_migrations, migrate


def row_to_dict(
    row: sqlite3.Row, json_fields: Iterable[str] = (), bool_fields: Iterable[str] = ()
) -> dict:
    """Convert a row to a dict, decoding JSON text columns and 0/1 flag columns.

    A NULL or empty JSON column becomes None."""
    data = dict(row)
    for key in json_fields:
        data[key] = json.loads(data[key]) if data[key] else None
    for key in bool_fields:
        data[key] = bool(data[key])
    return data


# One file per step in app/migrations/global_db/; see app/migrations/__init__.py.
MIGRATIONS = load_migrations("global_db")


@contextmanager
def open_sqlite(path: Path, migrations: list) -> Iterator[sqlite3.Connection]:
    """Connection with Row factory and foreign keys; applies pending migrations, commits on
    a clean exit and always closes."""
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        migrate(conn, migrations)
        yield conn
        conn.commit()
    finally:
        conn.close()


def connect():
    data = get_settings().bookforge_data
    data.mkdir(parents=True, exist_ok=True)
    return open_sqlite(data / "global.db", MIGRATIONS)
