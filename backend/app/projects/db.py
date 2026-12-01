"""SQLite database per project: data/projects/<slug>/project.db."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.migrations import load_migrations, migrate
from app.projects.store import project_dir

# One file per step in app/migrations/project_db/; see app/migrations/__init__.py.
MIGRATIONS = load_migrations("project_db")


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(project_dir(slug) / "project.db", timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        migrate(conn, MIGRATIONS)
        yield conn
        conn.commit()
    finally:
        conn.close()
