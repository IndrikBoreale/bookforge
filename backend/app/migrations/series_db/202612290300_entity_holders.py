"""Volumes whose own entry became one with that of the series (M34, `app/series/beginning.py`)."""

SQL = """
CREATE TABLE IF NOT EXISTS entity_holders (
    entity_id INTEGER NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    volume TEXT NOT NULL,
    PRIMARY KEY (entity_id, volume)
);
"""
