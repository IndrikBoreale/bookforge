"""Archive layout shared by export and import: member names, limits and the work folder.

See the docstring of `app.backup.archive` for the archive layout.
"""

import os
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


def extended(path: Path) -> Path:
    """On Windows, `path` in the form (`\\\\?\\C:\\...`) for which its limit of 259 characters does
    not hold."""
    if os.name != "nt" or str(path).startswith("\\\\?\\"):
        return path
    full = os.path.abspath(path)
    if full.startswith("\\\\"):
        return Path("\\\\?\\UNC" + full[1:])
    return Path("\\\\?\\" + full)


def longest_path() -> int | None:
    """How long the path of a file in a project may be; None where only its parts are limited."""
    if os.name != "nt":
        return None
    import ctypes

    # Can be switched off since Windows 10, for the whole computer
    return None if ctypes.WinDLL("ntdll").RtlAreLongPathsEnabled() else 259


def _staging_root() -> Path:
    """Work folder for restores; same file system as the projects, so moves are atomic. The paths
    in it may be longer than those in a project, so on Windows it has the `extended` form."""
    root = extended(get_settings().bookforge_data / ".restore")
    root.mkdir(parents=True, exist_ok=True)
    return root
