"""Global SQLite database data/global.db (library, passages, rules, sync)."""

import json
import sqlite3
from collections.abc import Iterable, Iterator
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

-- Stilvorlagen: Stilprofil eines Projekts zum Wiederverwenden, wird synchronisiert.
CREATE TABLE IF NOT EXISTS style_templates (
    sync_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    language TEXT NOT NULL,
    profile TEXT NOT NULL,
    style TEXT NOT NULL,
    naming_rules TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- Gelöschte synchronisierte Einträge, damit sie auch auf anderen Geräten verschwinden.
CREATE TABLE IF NOT EXISTS sync_tombstones (
    kind TEXT NOT NULL,
    sync_id TEXT NOT NULL,
    deleted_at TEXT NOT NULL,
    PRIMARY KEY (kind, sync_id)
);

CREATE TABLE IF NOT EXISTS sync_state (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""

NOW_SQL = "strftime('%Y-%m-%dT%H:%M:%f+00:00', 'now')"
NEW_ID_SQL = "lower(hex(randomblob(16)))"

# Triggers maintain sync IDs, change timestamps and tombstones so the rest of the code
# doesn't need to know about them.
TRIGGERS = f"""
CREATE TRIGGER IF NOT EXISTS rules_sync_id AFTER INSERT ON learned_rules
WHEN NEW.sync_id IS NULL
BEGIN
    UPDATE learned_rules SET sync_id = {NEW_ID_SQL} WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS rules_tombstone AFTER DELETE ON learned_rules
WHEN OLD.sync_id IS NOT NULL
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('rule', OLD.sync_id, {NOW_SQL});
END;
CREATE TRIGGER IF NOT EXISTS library_sync_id AFTER INSERT ON library_items
WHEN NEW.sync_id IS NULL OR NEW.updated_at IS NULL
BEGIN
    UPDATE library_items SET sync_id = coalesce(NEW.sync_id, {NEW_ID_SQL}),
        updated_at = coalesce(NEW.updated_at, NEW.created_at) WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS library_touch
AFTER UPDATE OF title, author, kind, language, weight, word_count ON library_items
WHEN NEW.updated_at IS OLD.updated_at
BEGIN
    UPDATE library_items SET updated_at = {NOW_SQL} WHERE id = NEW.id;
END;
CREATE TRIGGER IF NOT EXISTS library_tombstone AFTER DELETE ON library_items
WHEN OLD.kind = 'own' AND OLD.sync_id IS NOT NULL
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('text', OLD.sync_id, {NOW_SQL});
END;
CREATE TRIGGER IF NOT EXISTS library_unshare AFTER UPDATE OF kind ON library_items
WHEN OLD.kind = 'own' AND NEW.kind != 'own'
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('text', NEW.sync_id, {NOW_SQL});
END;
CREATE TRIGGER IF NOT EXISTS library_reshare AFTER UPDATE OF kind ON library_items
WHEN NEW.kind = 'own' AND OLD.kind != 'own'
BEGIN
    DELETE FROM sync_tombstones WHERE kind = 'text' AND sync_id = NEW.sync_id;
END;
CREATE TRIGGER IF NOT EXISTS templates_tombstone AFTER DELETE ON style_templates
BEGIN
    INSERT OR REPLACE INTO sync_tombstones (kind, sync_id, deleted_at)
    VALUES ('template', OLD.sync_id, {NOW_SQL});
END;
"""


def row_to_dict(
    row: sqlite3.Row, json_fields: Iterable[str] = (), bool_fields: Iterable[str] = ()
) -> dict:
    """Convert a row to a dict, decoding JSON text columns and 0/1 flag columns.

    A NULL or empty JSON column becomes None."""
    data = dict(row)
    for key in json_fields:
        data[key] = json.loads(data[key]) if data[key] else None
    for key in bool_fields:
        data[key] = bool(data[key])
    return data


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _migrate(conn: sqlite3.Connection) -> None:
    """Add new columns to older databases."""
    # M9: genre (NULL = applies to all genres)
    for table in ("library_items", "learned_rules", "finetune_jobs"):
        if "genre" not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN genre TEXT")
    library = _columns(conn, "library_items")
    for column in ("source_project", "sync_id", "updated_at", "fingerprint"):
        if column not in library:
            conn.execute(f"ALTER TABLE library_items ADD COLUMN {column} TEXT")
    if "sync_id" not in _columns(conn, "learned_rules"):
        conn.execute("ALTER TABLE learned_rules ADD COLUMN sync_id TEXT")
    conn.executescript(TRIGGERS)
    # Existing rows get sync IDs once.
    conn.execute(f"UPDATE learned_rules SET sync_id = {NEW_ID_SQL} WHERE sync_id IS NULL")
    conn.execute(
        f"UPDATE library_items SET sync_id = coalesce(sync_id, {NEW_ID_SQL}),"
        " updated_at = coalesce(updated_at, created_at)"
        " WHERE sync_id IS NULL OR updated_at IS NULL"
    )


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
