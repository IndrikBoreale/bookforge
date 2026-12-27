"""M32: what kind of call a Claude usage row was (call profile, effort, duration, stop reason,
1-hour cache writes, prompt length), and the same for the requests of submitted batches, whose
results arrive later without it. Rows from before keep the new columns empty."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "llm_usage", "profile")
    add_column(conn, "llm_usage", "effort")
    add_column(conn, "llm_usage", "duration_ms", "INTEGER")
    add_column(conn, "llm_usage", "stop_reason")
    add_column(conn, "llm_usage", "cache_write_1h_tokens", "INTEGER")
    add_column(conn, "llm_usage", "prompt_chars", "INTEGER")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS llm_batch_calls ("
        " batch_id TEXT NOT NULL,"
        " custom_id TEXT NOT NULL,"
        " profile TEXT,"
        " effort TEXT,"
        " prompt_chars INTEGER,"
        " created_at TEXT NOT NULL,"
        " PRIMARY KEY (batch_id, custom_id))"
    )
