"""SQLite database per project: data/projects/<slug>/project.db."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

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

-- Chapter workflow: planned -> plan_approved -> review_pending -> auto_checked -> approved.
-- Older projects used 'draft' for a chapter with text, which is now 'review_pending'.
UPDATE chapters SET status = 'review_pending' WHERE status = 'draft';

-- Logic problems found by a later whole-book check, shown at every chapter involved.
CREATE TABLE IF NOT EXISTS chapter_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapters TEXT NOT NULL DEFAULT '[]',
    category TEXT NOT NULL,
    severity TEXT NOT NULL,
    quote TEXT NOT NULL DEFAULT '',
    explanation TEXT NOT NULL DEFAULT '',
    suggestion TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open',
    fixed_chapter INTEGER,
    created_at TEXT NOT NULL,
    resolved_at TEXT
);
"""


@contextmanager
def connect(slug: str) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(project_dir(slug) / "project.db", timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        conn.executescript(SCHEMA)
        yield conn
        conn.commit()
    finally:
        conn.close()
