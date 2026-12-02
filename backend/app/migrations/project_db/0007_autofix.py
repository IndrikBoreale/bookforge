"""M20 whole-book review auto-fix: per-chapter quotes, source and fingerprint of a logic
issue, and the located edit proposals (issue_fixes) with the base version of each chapter."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    # [{"chapter": n, "quote": "..."}], one quote per chapter involved
    add_column(conn, "chapter_issues", "quotes", "TEXT NOT NULL DEFAULT '[]'")
    # Where the finding came from: review (M5), later also plan (M11) and state (M12)
    add_column(conn, "chapter_issues", "source", "TEXT NOT NULL DEFAULT 'review'")
    # Category, chapters and normalized quote, so a later review recognizes the finding
    add_column(conn, "chapter_issues", "fingerprint", "TEXT NOT NULL DEFAULT ''")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS issue_fixes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            issue_id INTEGER NOT NULL,
            status TEXT NOT NULL,
            instruction TEXT NOT NULL DEFAULT '',
            question TEXT NOT NULL DEFAULT '',
            passages TEXT NOT NULL DEFAULT '[]',
            edits TEXT NOT NULL DEFAULT '[]',
            bases TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL,
            resolved_at TEXT
        )
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_issue_fixes_issue ON issue_fixes (issue_id)")
