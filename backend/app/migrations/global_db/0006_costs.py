"""M13: Claude usage and per-project budgets (app/costs/tracker.py)."""

SQL = """
CREATE TABLE IF NOT EXISTS llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT,
    chapter INTEGER,
    action TEXT NOT NULL,
    model TEXT NOT NULL,
    batch INTEGER NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_llm_usage_project ON llm_usage(project, chapter);

CREATE TABLE IF NOT EXISTS project_budgets (
    project TEXT PRIMARY KEY,
    limit_usd REAL NOT NULL,
    updated_at TEXT NOT NULL
);
"""
