"""A holder that only describes the entry (M34): it had none of its own that became one with it."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "entity_holders", "described", "INTEGER NOT NULL DEFAULT 0")
