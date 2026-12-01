"""M11: outline, plot threads and setups (formerly created on demand)."""

SQL = """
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
