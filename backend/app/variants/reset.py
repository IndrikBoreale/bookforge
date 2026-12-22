"""Takes a copied project database back to the plan from the branch on (M31): the outline and
the planned chapters stay, everything the replaced turn of the story left behind goes."""

import json
import sqlite3

from app.outline.models import THREAD_ORDER
from app.outline.store import threads

# Jobs, reports and events belong to the original
EMPTIED = (
    "translation_jobs",
    "autofix_jobs",
    "beta_jobs",
    "book_reports",
    "activity_events",
)
# Rows of a chapter: table -> chapter column
CHAPTER_ROWS = {
    "chapter_versions": "chapter",
    "chapter_timeline": "chapter",
    "entity_states": "chapter",
    "relations": "chapter",
    "chapter_questions": "chapter",
    "beta_recaps": "chapter",
    "beta_reactions": "chapter",
    "story_recaps": "through",
}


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


def trim_threads(conn: sqlite3.Connection, start: int) -> None:
    """Only what happens before `start` stays."""
    for thread in threads.list(conn):
        kept = [e for e in thread.events if e.chapter < start]
        if len(kept) == len(thread.events):
            continue
        if not kept and thread.proposed:
            conn.execute("DELETE FROM plot_threads WHERE id = ?", (thread.id,))
            continue
        status = max((e.kind for e in kept), key=THREAD_ORDER.__getitem__, default="opened")
        events = json.dumps([e.model_dump() for e in kept], ensure_ascii=False)
        conn.execute(
            "UPDATE plot_threads SET events = ?, status = ? WHERE id = ?",
            (events, status, thread.id),
        )
    # Setups of a removed proposal no longer belong to a thread
    conn.execute(
        "UPDATE setups SET thread_id = NULL WHERE thread_id NOT IN (SELECT id FROM plot_threads)"
    )


def trim_setups(conn: sqlite3.Connection, start: int, written: int) -> None:
    """A setup planted from the branch on is planned again by itself: its chapter has no text.
    Only proposals read from a replaced text go, planned ones lie after the last text."""
    conn.execute(
        "DELETE FROM setups WHERE proposed = 1 AND planted_chapter BETWEEN ? AND ?",
        (start, written),
    )
    conn.execute(
        "UPDATE setups SET status = 'planted', resolved_chapter = NULL"
        " WHERE status = 'paid_off' AND resolved_chapter >= ?",
        (start,),
    )
