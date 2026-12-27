"""M32: what is needed to ask a refused part of a batch once more, exactly once: a hash of the
request as sent, when its repeat was started, how often, and its answer; and when the usage of
the request was booked, so that reading a batch again does not book it again."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "llm_batch_calls", "request_hash")
    add_column(conn, "llm_batch_calls", "repeat_at")
    add_column(conn, "llm_batch_calls", "repeat_tries", "INTEGER NOT NULL DEFAULT 0")
    add_column(conn, "llm_batch_calls", "repeat_text")
    add_column(conn, "llm_batch_calls", "booked_at")
