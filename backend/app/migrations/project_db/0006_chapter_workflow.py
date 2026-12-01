"""M3.1 chapter workflow: planned -> plan_approved -> review_pending -> auto_checked ->
approved. Older projects used 'draft' for a chapter with text, now 'review_pending'.
chapter_issues: logic problems found by a later whole-book check, shown at every
chapter involved."""

SQL = """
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
