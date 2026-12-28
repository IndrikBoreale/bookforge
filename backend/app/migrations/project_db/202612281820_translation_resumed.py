"""When a batch translation that had been given up went on (translation/batch.py)."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "translation_jobs", "resumed_at", "TEXT")
