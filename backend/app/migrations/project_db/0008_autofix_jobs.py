"""M20 "Propose all" as a batch: one Batch API job per run, with the located passages of
each finding, so the proposals can be stored when the batch has ended."""

SQL = """
CREATE TABLE IF NOT EXISTS autofix_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    status TEXT NOT NULL,
    items TEXT NOT NULL DEFAULT '{}',
    states TEXT NOT NULL DEFAULT '{}',
    errors TEXT NOT NULL DEFAULT '{}',
    counts TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    finished_at TEXT
);
"""
