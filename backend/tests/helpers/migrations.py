"""Shared helper of the migration tests."""

import sqlite3


def make_old(path, version: int) -> None:
    """Turn a database into one left by code from before name-based tracking."""
    conn = sqlite3.connect(path)
    conn.execute("DROP TABLE IF EXISTS schema_migrations")
    conn.execute(f"PRAGMA user_version = {version}")
    conn.commit()
    conn.close()
