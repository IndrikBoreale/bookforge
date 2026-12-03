"""M21: reading run of the simulated beta readers (recaps, reactions, jobs)."""

SQL = """
CREATE TABLE IF NOT EXISTS beta_recaps (
    chapter INTEGER NOT NULL,
    text_hash TEXT NOT NULL,
    recap TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (chapter, text_hash)
);
CREATE TABLE IF NOT EXISTS beta_reactions (
    chapter INTEGER NOT NULL,
    persona_id INTEGER NOT NULL,
    input_hash TEXT NOT NULL,
    text_hash TEXT NOT NULL,
    job_id INTEGER,
    model TEXT NOT NULL DEFAULT '',
    data TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    PRIMARY KEY (chapter, persona_id)
);
CREATE TABLE IF NOT EXISTS beta_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    status TEXT NOT NULL,
    phase TEXT NOT NULL,
    batch_id TEXT,
    scope TEXT NOT NULL,
    model TEXT NOT NULL,
    chapters TEXT NOT NULL DEFAULT '[]',
    personas TEXT NOT NULL DEFAULT '[]',
    states TEXT NOT NULL DEFAULT '{}',
    errors TEXT NOT NULL DEFAULT '{}',
    counts TEXT NOT NULL DEFAULT '{}',
    hashes TEXT NOT NULL DEFAULT '{}',
    claimed_at TEXT,
    created_at TEXT NOT NULL,
    finished_at TEXT
);
"""
