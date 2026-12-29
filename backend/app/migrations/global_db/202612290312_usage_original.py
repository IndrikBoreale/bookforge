"""The original of a translation, stored with each Claude call (#520), so the costs of a series
still find it when the project of the translation is gone. Filled for the translations that are
here; the calls of those deleted before stay without one."""

import logging
import sqlite3
from pathlib import Path

import yaml

from app.migrations import add_column

log = logging.getLogger(__name__)


def _translations(root: Path) -> dict[str, str]:
    """Slug and original. A file that cannot be read is left out: as long as its project is here,
    app/series/costs.py looks there."""
    found = {}
    for path in root.glob("*/project.yaml"):
        try:
            project = yaml.safe_load(path.read_text("utf-8"))
        except (OSError, ValueError, yaml.YAMLError):
            log.warning("%s cannot be read: its calls stay without an original", path)
            continue
        if isinstance(project, dict) and isinstance(project.get("translation_of"), str):
            found[path.parent.name] = project["translation_of"]
    return found


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "llm_usage", "original")
    file = conn.execute("PRAGMA database_list").fetchone()[2]
    if not file:  # In memory
        return
    conn.executemany(
        "UPDATE llm_usage SET original = ? WHERE project = ? AND original IS NULL",
        [
            (original, slug)
            for slug, original in _translations(Path(file).parent / "projects").items()
        ],
    )
