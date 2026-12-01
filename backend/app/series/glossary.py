"""Translation glossary shared across a series: once an English name for a series entity
is confirmed in the translation of one volume, the translations of all other volumes
reuse it. Series entities appear in a translation glossary with negative source IDs."""

import json
from datetime import UTC, datetime

from app.bible.models import Entity
from app.db import row_to_dict
from app.series.db import connect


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


def share(source_slug: str, entry) -> None:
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
