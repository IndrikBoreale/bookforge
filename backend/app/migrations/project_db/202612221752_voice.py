"""Voice profile of a character (app/bible/models.py `Voice`), as JSON on the Bible entry."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "entities", "voice", "TEXT NOT NULL DEFAULT '{}'")
