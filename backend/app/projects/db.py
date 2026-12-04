"""SQLite database per project: data/projects/<slug>/project.db."""

from app.db import open_sqlite
from app.migrations import load_migrations
from app.projects.store import project_dir

# One file per step in app/migrations/project_db/; see app/migrations/__init__.py.
MIGRATIONS = load_migrations("project_db")


def connect(slug: str):
    return open_sqlite(project_dir(slug) / "project.db", MIGRATIONS)
