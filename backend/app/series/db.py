"""SQLite database per series: data/series/<slug>/series.db (series Bible, overrides,
volume summaries, shared translation glossary)."""

from app.db import open_sqlite
from app.migrations import load_migrations

# One file per step in app/migrations/series_db/; see app/migrations/__init__.py.
MIGRATIONS = load_migrations("series_db")


def connect(slug: str):
    from app.series.store import series_dir

    return open_sqlite(series_dir(slug) / "series.db", MIGRATIONS)
