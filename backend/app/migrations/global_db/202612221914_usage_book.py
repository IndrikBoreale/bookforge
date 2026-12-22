"""M31: the book a Claude call counts towards (the original for a plot variant). Until now
every project was a book of its own."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "llm_usage", "book")
    conn.execute("UPDATE llm_usage SET book = project WHERE book IS NULL")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_llm_usage_book ON llm_usage(book)")
