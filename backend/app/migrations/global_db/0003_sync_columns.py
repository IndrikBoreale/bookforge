"""M10: sync columns for library items and learned rules."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    for column in ("source_project", "sync_id", "updated_at", "fingerprint"):
        add_column(conn, "library_items", column)
    add_column(conn, "learned_rules", "sync_id")
