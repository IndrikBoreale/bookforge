"""Base schema: library, passages, learned rules, fine-tune jobs, learning runs,
style templates and sync state."""

SQL = """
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

-- Style rules learned from corrections, shared across projects per language.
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

-- Neutral rewrites of the author's own texts as training data for the style model.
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

-- Style templates: a project's style profile for reuse; synced.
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

-- Deleted synced entries, so they also disappear on other devices.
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
