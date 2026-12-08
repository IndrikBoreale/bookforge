"""Series Bible entries marked "always include" go into every chapter prompt of a volume,
like the volume Bible's own flag (generation/bible_select.py)."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "entities", "always_include", "INTEGER NOT NULL DEFAULT 0")
