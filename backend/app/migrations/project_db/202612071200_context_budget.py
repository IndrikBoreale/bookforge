"""Capped prompt context: the condensed story recap per chapter boundary and the Bible's
"always include" flag (generation/recap.py, generation/bible_select.py)."""

import sqlite3

from app.migrations import add_column

CREATE_RECAPS = """
CREATE TABLE IF NOT EXISTS story_recaps (
    through INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
)
"""


def up(conn: sqlite3.Connection) -> None:
    conn.execute(CREATE_RECAPS)
    add_column(conn, "entities", "always_include", "INTEGER NOT NULL DEFAULT 0")
