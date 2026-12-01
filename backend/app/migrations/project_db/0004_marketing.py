"""M15: KDP marketing texts (formerly created on demand)."""

SQL = """
CREATE TABLE IF NOT EXISTS marketing (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""
