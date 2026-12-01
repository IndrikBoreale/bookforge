"""SQLite database per project: data/projects/<slug>/project.db."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager

from app.migrations import Migration, add_column, migrate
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

-- Name suggestions rejected by the author: not suggested again during extraction.
CREATE TABLE IF NOT EXISTS rejected_names (
    name_key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Check findings ignored by the author (rule + passage); apply project-wide.
CREATE TABLE IF NOT EXISTS ignored_issues (
    issue_key TEXT PRIMARY KEY,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS book_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Translation projects only: names from the original's story bible and their translation.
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

# M3.1 chapter workflow: planned -> plan_approved -> review_pending -> auto_checked ->
# approved. Older projects used 'draft' for a chapter with text, now 'review_pending'.
# chapter_issues: logic problems found by a later whole-book check, shown at every chapter
# involved.
CHAPTER_WORKFLOW_SCHEMA = """
UPDATE chapters SET status = 'review_pending' WHERE status = 'draft';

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


def _planned_thread_chapters(conn: sqlite3.Connection) -> None:
    """Planned opening and resolution chapter of plot threads (None = flexible)."""
    add_column(conn, "plot_threads", "planned_open_chapter", "INTEGER")
    add_column(conn, "plot_threads", "planned_resolve_chapter", "INTEGER")


# Append new steps at the end; see app/migrations.py.
MIGRATIONS: list[Migration] = [
    SCHEMA,
    OUTLINE_SCHEMA,
    TIMELINE_SCHEMA,
    MARKETING_SCHEMA,
    _planned_thread_chapters,
    CHAPTER_WORKFLOW_SCHEMA,
]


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
