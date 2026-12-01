"""Planned opening and resolution chapter of plot threads."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    """Planned opening and resolution chapter of plot threads (None = flexible)."""
    add_column(conn, "plot_threads", "planned_open_chapter", "INTEGER")
    add_column(conn, "plot_threads", "planned_resolve_chapter", "INTEGER")
