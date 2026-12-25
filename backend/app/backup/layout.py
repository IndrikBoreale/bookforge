"""Archive layout shared by export and import: member names, limits and the work folder.

See the docstring of `app.backup.archive` for the archive layout.
"""

import re
from pathlib import Path

from app.config import get_settings

MANIFEST = "manifest.json"
PREFIX = "project/"
DB_FILE = "project.db"
SERIES_PREFIX = "series/"
SERIES_FILE = "series.yaml"
SERIES_DB = "series.db"
# In the archived project folder of a plot variant or translation: the series entries its IDs
# refer to
SERIES_ENTRIES = "series_entries.json"
# Never archived: SQLite side files and leftovers of atomic writes.
SKIP_SUFFIXES = ("-journal", "-wal", "-shm", ".tmp", ".part")
# Nor what only says what runs right now: it changes while the archive is written, and restored it
# would tell of work that never was interrupted (generation/writing.py).
SKIP_FILES = ("jobs/writing.json",)
# Upper bound for the unpacked size, protects against zip bombs.
MAX_UNPACKED_BYTES = 4 * 1024**3
SLUG_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,62}")


def _staging_root() -> Path:
    """Work folder for restores; same file system as the projects, so moves are atomic."""
    root = get_settings().bookforge_data / ".restore"
    root.mkdir(parents=True, exist_ok=True)
    return root
