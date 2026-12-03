"""Word target per planned chapter (book planning with length limits)."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    """Word target of an outline entry (None = the project's chapter length)."""
    add_column(conn, "outline_entries", "target_words", "INTEGER")
