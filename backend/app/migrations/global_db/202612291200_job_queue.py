"""M35: Claude tasks that wait for their turn, across all books."""

SQL = """
CREATE TABLE IF NOT EXISTS job_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    project TEXT NOT NULL,
    chapter INTEGER,
    status TEXT NOT NULL DEFAULT 'waiting',
    position INTEGER NOT NULL,
    action TEXT NOT NULL,
    budget_confirmed INTEGER NOT NULL DEFAULT 0,
    result TEXT,
    error TEXT,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_job_queue_active
    ON job_queue (project, kind, COALESCE(chapter, 0)) WHERE status IN ('waiting', 'running');
"""
