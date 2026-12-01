"""M12: timeline and character state (formerly created on demand)."""

SQL = """
CREATE TABLE IF NOT EXISTS chapter_timeline (
    chapter INTEGER PRIMARY KEY,
    time_anchor TEXT NOT NULL DEFAULT '',
    duration TEXT NOT NULL DEFAULT '',
    events TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'confirmed',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entity_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chapter INTEGER NOT NULL,
    entity_id INTEGER NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    condition TEXT NOT NULL DEFAULT '',
    knowledge TEXT NOT NULL DEFAULT '',
    possessions TEXT NOT NULL DEFAULT '',
    relationships TEXT NOT NULL DEFAULT '',
    special TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'confirmed',
    updated_at TEXT NOT NULL,
    UNIQUE (chapter, entity_id)
);
CREATE INDEX IF NOT EXISTS idx_entity_states_entity ON entity_states(entity_id);
"""
