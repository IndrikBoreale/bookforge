"""M21: reader personas for the simulated beta readers."""

SQL = """
CREATE TABLE IF NOT EXISTS beta_personas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    portrait TEXT NOT NULL DEFAULT '',
    age_group TEXT NOT NULL DEFAULT '',
    reading_habits TEXT NOT NULL DEFAULT '',
    genre_expectations TEXT NOT NULL DEFAULT '',
    focus TEXT NOT NULL DEFAULT '[]',
    pet_peeves TEXT NOT NULL DEFAULT '[]',
    patience TEXT NOT NULL DEFAULT 'medium',
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""
