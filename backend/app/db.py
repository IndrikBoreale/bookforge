"""Globale SQLite-Datenbank data/global.db (Bibliothek, Passagen, später gelernte Regeln)."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.config import get_settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS library_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL,
    language TEXT NOT NULL,
    weight REAL NOT NULL,
    filename TEXT NOT NULL,
    word_count INTEGER NOT NULL DEFAULT 0,
    metrics TEXT,
    index_status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    source_project TEXT
);
CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id INTEGER NOT NULL REFERENCES library_items(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    text TEXT NOT NULL,
    vector BLOB
);
CREATE INDEX IF NOT EXISTS idx_passages_item ON passages(item_id);

-- Aus Korrekturen gelernte Stilregeln, projektübergreifend je Sprache.
CREATE TABLE IF NOT EXISTS learned_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    language TEXT NOT NULL,
    text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'proposed',
    evidence_count INTEGER NOT NULL DEFAULT 1,
    examples TEXT NOT NULL DEFAULT '[]',
    sources TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Neutrale Umschreibungen eigener Texte als Trainingsdaten für das Stilmodell.
CREATE TABLE IF NOT EXISTS finetune_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    language TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    status TEXT NOT NULL,
    passages TEXT NOT NULL,
    results TEXT NOT NULL DEFAULT '{}',
    failed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS learning_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    chapter INTEGER NOT NULL,
    status TEXT NOT NULL,
    changes INTEGER NOT NULL DEFAULT 0,
    new_rules INTEGER NOT NULL DEFAULT 0,
    updated_rules INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL
);
"""


def _migrate(conn: sqlite3.Connection) -> None:
    """Ältere Datenbanken um neue Spalten ergänzen."""
    columns = {r[1] for r in conn.execute("PRAGMA table_info(library_items)")}
    if "source_project" not in columns:
        conn.execute("ALTER TABLE library_items ADD COLUMN source_project TEXT")
    # M9: Genre (NULL = gilt für alle Genres)
    for table in ("library_items", "learned_rules", "finetune_jobs"):
        columns = {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}
        if "genre" not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN genre TEXT")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    data = get_settings().bookforge_data
    data.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(data / "global.db", timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript(SCHEMA)
        _migrate(conn)
        yield conn
        conn.commit()
    finally:
        conn.close()
