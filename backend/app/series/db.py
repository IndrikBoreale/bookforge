"""SQLite database per series: data/series/<slug>/series.db (series Bible, overrides,
volume summaries, shared translation glossary)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.migrations import Migration, migrate

SCHEMA = """
CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    attributes TEXT NOT NULL DEFAULT '{}',
    first_chapter INTEGER,
    first_volume INTEGER NOT NULL DEFAULT 1,
    origin TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- A volume's own description of an entity for its time. Applies from that volume on
-- until a later volume overrides it again.
CREATE TABLE IF NOT EXISTS entity_overrides (
    entity_id INTEGER NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    volume TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    attributes TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (entity_id, volume)
);

-- Compact recap of a finished volume for the context of later volumes.
CREATE TABLE IF NOT EXISTS volume_summaries (
    volume TEXT PRIMARY KEY,
    summary TEXT NOT NULL,
    generated INTEGER NOT NULL DEFAULT 0,
    approved_chapters INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

-- Confirmed English names of series entities, shared by the translations of all volumes.
CREATE TABLE IF NOT EXISTS glossary (
    entity_id INTEGER PRIMARY KEY REFERENCES entities(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    keep INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);
"""

# Append new steps at the end; see app/migrations.py.
MIGRATIONS: list[Migration] = [SCHEMA]


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    from app.series.store import series_dir

    conn = sqlite3.connect(series_dir(slug) / "series.db", timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        migrate(conn, MIGRATIONS)
        yield conn
        conn.commit()
    finally:
        conn.close()
