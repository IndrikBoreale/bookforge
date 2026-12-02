"""M20 verification: the result of the Haiku check after a fix was accepted (JSON, or NULL
while not checked)."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "issue_fixes", "verification", "TEXT")
