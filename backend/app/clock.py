"""The one timestamp format stored in databases and JSON files."""

from datetime import UTC, datetime


def now_iso() -> str:
    return datetime.now(UTC).isoformat()
