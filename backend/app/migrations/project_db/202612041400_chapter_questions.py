"""M26: clarifying questions Claude asks before a chapter draft, with the author's answers."""

SQL = """
CREATE TABLE IF NOT EXISTS chapter_questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter INTEGER NOT NULL,
    question TEXT NOT NULL,
    options TEXT NOT NULL DEFAULT '[]',
    entity_name TEXT,
    entity_type TEXT,
    answer TEXT,
    target TEXT NOT NULL DEFAULT 'note',
    entity_id INTEGER,
    created_at TEXT NOT NULL,
    answered_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_chapter_questions_chapter ON chapter_questions (chapter);
"""
