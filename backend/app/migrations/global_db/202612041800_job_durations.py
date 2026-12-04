"""M27: durations of finished background jobs, for the remaining-time estimate."""

SQL = """
CREATE TABLE IF NOT EXISTS job_durations (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    seconds REAL NOT NULL,
    finished_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_job_durations_kind ON job_durations (kind, finished_at);
"""
