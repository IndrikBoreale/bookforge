"""Translation glossary shared across a series: once an English name for a series entity
is confirmed in the translation of one volume, the translations of all other volumes
reuse it. Series entities appear in a translation glossary with negative source IDs."""

import json
from datetime import UTC, datetime

from app.backup.layout import SERIES_ENTRIES
from app.bible.models import Entity
from app.db import row_to_dict
from app.projects import db as project_db
from app.projects import store as projects
from app.series.db import connect
from app.translation.models import GlossaryEntry


def _series_of(source_slug: str) -> str | None:
    from app.series.store import find_series_of

    series = find_series_of(source_slug)
    return series.slug if series else None


def source_entities(source_slug: str) -> list[Entity]:
    """Series entries the original volume sees (IDs negated)."""
    from app.generation.context import series_entities

    return series_entities(source_slug)


def shared_entries(source_slug: str) -> dict[int, dict]:
    """Confirmed English names from the series glossary, keyed by negative source ID."""
    series = _series_of(source_slug)
    if series is None:
        return {}
    with connect(series) as conn:
        rows = conn.execute("SELECT * FROM glossary").fetchall()
    entries = [row_to_dict(r, json_fields=("aliases",), bool_fields=("keep",)) for r in rows]
    return {
        -e["entity_id"]: {
            "name": e["name"],
            "aliases": e["aliases"],
            "description": e["description"],
            "keep": e["keep"],
            "reason": e["reason"],
        }
        for e in entries
    }


def _translations(source_slug: str) -> list[str]:
    return [p.slug for p in projects.list_projects() if p.translation_of == source_slug]


def remap(source_slug: str, old_id: int, new_id: int) -> None:
    """An entry of the original moved to another Bible (series promotion or back) and has a new
    ID. A row already there belongs to an entry that no longer exists and is replaced. The series
    keeps a name it has: the entry only came back to it (`removal._undo`)."""
    for slug in _translations(source_slug):
        with project_db.connect(slug) as conn:
            conn.execute(
                "UPDATE OR REPLACE glossary SET source_id = ? WHERE source_id = ?",
                (new_id, old_id),
            )
        share_new(source_slug, slug, new_id)


def share_new(source_slug: str, translation: str, source_id: int) -> None:
    """Shares the row of a translation unless the series has a name for the entry."""
    with project_db.connect(translation) as conn:
        row = conn.execute("SELECT * FROM glossary WHERE source_id = ?", (source_id,)).fetchone()
    if row is not None and source_id not in shared_entries(source_slug):
        data = row_to_dict(row, json_fields=("aliases", "source_aliases"))
        share(source_slug, GlossaryEntry.model_validate(data))


def forget_series(source_slug: str) -> None:
    """Before a standalone book joins a series: names of entries of a former series would
    otherwise belong to whichever entry has that ID in the new one."""
    for slug in _translations(source_slug):
        with project_db.connect(slug) as conn:
            conn.execute("DELETE FROM glossary WHERE source_id < 0")
        # A restore must not map the names of the new series (`app.backup.glossary_ids`)
        (projects.project_dir(slug) / SERIES_ENTRIES).unlink(missing_ok=True)


def share(source_slug: str, entry: GlossaryEntry) -> None:
    """Store a confirmed glossary entry of a series entity in the series glossary."""
    if entry.source_id >= 0 or entry.status != "confirmed":
        return
    series = _series_of(source_slug)
    if series is None:
        return
    with connect(series) as conn:
        if not conn.execute("SELECT 1 FROM entities WHERE id = ?", (-entry.source_id,)).fetchone():
            return
        conn.execute(
            "INSERT OR REPLACE INTO glossary (entity_id, name, aliases, description, keep,"
            " reason, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                -entry.source_id,
                entry.name,
                json.dumps(entry.aliases, ensure_ascii=False),
                entry.description,
                int(entry.keep),
                entry.reason,
                datetime.now(UTC).isoformat(),
            ),
        )
