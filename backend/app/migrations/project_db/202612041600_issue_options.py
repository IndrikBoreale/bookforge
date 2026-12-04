"""M26: resolution options of a whole-book finding, shown as a decision card."""

from app.migrations import add_column


def up(conn) -> None:
    add_column(conn, "chapter_issues", "options", "TEXT NOT NULL DEFAULT '[]'")
