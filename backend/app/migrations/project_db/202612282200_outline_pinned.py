"""Chapters of the outline the author keeps when Claude proposes the outline again."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "outline_entries", "pinned", "INTEGER NOT NULL DEFAULT 0")
