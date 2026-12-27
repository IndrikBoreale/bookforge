"""M32: what is needed to ask a refused part of a batch once more, exactly once: a hash of the
request as sent, when the repeat was started and its answer."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "llm_batch_calls", "request_hash")
    add_column(conn, "llm_batch_calls", "repeat_at")
    add_column(conn, "llm_batch_calls", "repeat_text")
