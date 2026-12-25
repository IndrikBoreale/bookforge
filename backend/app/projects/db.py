"""SQLite database per project: data/projects/<slug>/project.db."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.db import open_sqlite
from app.migrations import load_migrations
from app.projects.store import project_dir

# One file per step in app/migrations/project_db/; see app/migrations/__init__.py.
MIGRATIONS = load_migrations("project_db")


def connect(slug: str):
    return open_sqlite(project_dir(slug) / "project.db", MIGRATIONS)


@contextmanager
def writing(slug: str) -> Iterator[sqlite3.Connection]:
    """One write transaction from the start: what is read in it cannot change before it ends.
    Do not write through a second connection meanwhile, it would wait for this one."""
    with connect(slug) as conn:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
