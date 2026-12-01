"""SQLite database per project: data/projects/<slug>/project.db."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.migrations import Migration, migrate
from app.projects.store import project_dir

SCHEMA = """
CREATE TABLE IF NOT EXISTS entities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    attributes TEXT NOT NULL DEFAULT '{}',
    first_chapter INTEGER,
    status TEXT NOT NULL DEFAULT 'confirmed',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(type);

-- Vom Autor verworfene Namensvorschläge: werden bei der Extraktion nicht erneut vorgeschlagen.
CREATE TABLE IF NOT EXISTS rejected_names (
    name_key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Vom Autor ignorierte Prüfhinweise (Regel + Textstelle), gelten projektweit.
CREATE TABLE IF NOT EXISTS ignored_issues (
    issue_key TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS book_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Nur in Übersetzungsprojekten: Namen der Story Bible des Originals und ihre Übersetzung.
CREATE TABLE IF NOT EXISTS glossary (
    source_id INTEGER PRIMARY KEY,
    type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    source_aliases TEXT NOT NULL DEFAULT '[]',
    name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '[]',
    description TEXT NOT NULL DEFAULT '',
    keep INTEGER NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'proposed',
    target_entity_id INTEGER
);

CREATE TABLE IF NOT EXISTS translation_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    status TEXT NOT NULL,
    chapters TEXT NOT NULL,
    results TEXT NOT NULL DEFAULT '{}',
    counts TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS chapters (
    number INTEGER PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    brief TEXT NOT NULL DEFAULT '',
    beats TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'planned',
    summary TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    approved_at TEXT
);

CREATE TABLE IF NOT EXISTS chapter_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter INTEGER NOT NULL REFERENCES chapters(number) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    kind TEXT NOT NULL,
    content TEXT NOT NULL,
    feedback TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    UNIQUE (chapter, version)
);
"""

# Feature tables (outline, timeline, marketing), formerly created on demand by their modules.
OUTLINE_SCHEMA = """
CREATE TABLE IF NOT EXISTS outline_entries (
    number INTEGER PRIMARY KEY,
    title TEXT NOT NULL DEFAULT '',
    goal TEXT NOT NULL DEFAULT '',
    events TEXT NOT NULL DEFAULT '',
    pov TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS outline_meta (
    key TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS plot_threads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'opened',
    events TEXT NOT NULL DEFAULT '[]',
    proposed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS setups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    description TEXT NOT NULL,
    payoff TEXT NOT NULL DEFAULT '',
    planted_chapter INTEGER,
    payoff_chapter INTEGER,
    status TEXT NOT NULL DEFAULT 'planted',
    resolved_chapter INTEGER,
    thread_id INTEGER,
    proposed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

TIMELINE_SCHEMA = """
CREATE TABLE IF NOT EXISTS chapter_timeline (
    chapter INTEGER PRIMARY KEY,
    time_anchor TEXT NOT NULL DEFAULT '',
    duration TEXT NOT NULL DEFAULT '',
    events TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'confirmed',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entity_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter INTEGER NOT NULL,
    entity_id INTEGER NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    condition TEXT NOT NULL DEFAULT '',
    knowledge TEXT NOT NULL DEFAULT '',
    possessions TEXT NOT NULL DEFAULT '',
    relationships TEXT NOT NULL DEFAULT '',
    special TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'confirmed',
    updated_at TEXT NOT NULL,
    UNIQUE (chapter, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_entity_states_entity ON entity_states(entity_id);
"""

MARKETING_SCHEMA = """
CREATE TABLE IF NOT EXISTS marketing (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""

# Append new steps at the end; see app/migrations.py.
MIGRATIONS: list[Migration] = [SCHEMA, OUTLINE_SCHEMA, TIMELINE_SCHEMA, MARKETING_SCHEMA]


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(project_dir(slug) / "project.db", timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        migrate(conn, MIGRATIONS)
        yield conn
        conn.commit()
    finally:
        conn.close()
