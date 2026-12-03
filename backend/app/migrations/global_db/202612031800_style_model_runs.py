"""M22: history of style-model retraining runs (one row per run, all languages and genres)."""

import sqlite3


def up(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS style_model_runs (
            id TEXT PRIMARY KEY,
            language TEXT NOT NULL,
            genre TEXT NOT NULL,
            mode TEXT NOT NULL,
            status TEXT NOT NULL,
            phase TEXT,
            progress INTEGER NOT NULL DEFAULT 0,
            train_examples INTEGER NOT NULL DEFAULT 0,
            result TEXT,
            error TEXT,
            log_excerpt TEXT,
            run_dir TEXT NOT NULL,
            started_at TEXT NOT NULL,
            finished_at TEXT
        )
        """
    )
