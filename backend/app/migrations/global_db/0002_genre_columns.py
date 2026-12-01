"""M9: genre columns (NULL = applies to all genres)."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    # M9: genre (NULL = applies to all genres)
    for table in ("library_items", "learned_rules", "finetune_jobs"):
        add_column(conn, table, "genre")
