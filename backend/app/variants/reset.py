"""Takes a copied project database back to the plan from the branch on (M31): the outline and
the planned chapters stay, everything the replaced turn of the story left behind goes."""

import sqlite3

from app import story_data
from app.outline.trim import trim_setups, trim_threads

# Jobs, reports and events belong to the original
EMPTIED = tuple(name for name, table in story_data.TABLES.items() if table.history)
# Rows of a chapter: table -> chapter column. The chapters themselves stay as the plan.
CHAPTER_ROWS = {name: row for name, row in story_data.ROWS.items() if name != "chapters"}


def last_written(conn: sqlite3.Connection) -> int:
    return conn.execute("SELECT coalesce(max(chapter), 0) FROM chapter_versions").fetchone()[0]


def from_chapter(conn: sqlite3.Connection, start: int) -> None:
    """`start`: the first chapter of the new turn."""
    written = last_written(conn)
    for table in EMPTIED:
        conn.execute(f"DELETE FROM {table}")
    for table, column in CHAPTER_ROWS.items():
        conn.execute(f"DELETE FROM {table} WHERE {column} >= ?", (start,))
    conn.execute(
        "UPDATE chapters SET beats = '', summary = '', status = 'planned', approved_at = NULL"
        " WHERE number >= ?",
        (start,),
    )
    # A finding stays only if every chapter it names is shared
    conn.execute(
        "DELETE FROM chapter_issues WHERE EXISTS"
        " (SELECT 1 FROM json_each(chapter_issues.chapters) WHERE value >= ?)",
        (start,),
    )
    conn.execute("DELETE FROM issue_fixes WHERE issue_id NOT IN (SELECT id FROM chapter_issues)")
    conn.execute("DELETE FROM entities WHERE status = 'proposed' AND first_chapter >= ?", (start,))
    trim_threads(conn, start)
    trim_setups(conn, start, written)
