"""Aufbau des Sync-Repos und gemeinsame Hilfen für Export und Import.

manifest.json
rules/<sync_id>.json
texts/<sync_id>/meta.json + text.md
templates/<sync_id>.json
"""

import json
from datetime import UTC, datetime
from pathlib import Path

FORMAT = 1
MANIFEST = "manifest.json"
RULES = "rules"
TEXTS = "texts"
TEMPLATES = "templates"
META = "meta.json"
TEXT = "text.md"


def dumps(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_if_changed(path: Path, content: str) -> None:
    if path.is_file() and path.read_text("utf-8") == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, "utf-8", newline="\n")


def parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def tombstone(sync_id: str, deleted_at: str) -> dict:
    return {"sync_id": sync_id, "deleted": True, "updated_at": deleted_at}
