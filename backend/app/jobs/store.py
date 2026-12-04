"""Durations of finished jobs in the global database (table job_durations)."""

from datetime import datetime
from statistics import median

from app.db import connect

KEEP = 20  # durations per kind used for the estimate


def record(job_id: str, kind: str, started: datetime, finished: datetime) -> None:
    seconds = max(0.0, (finished - started).total_seconds())
    with connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO job_durations (id, kind, seconds, finished_at)"
            " VALUES (?, ?, ?, ?)",
            (job_id, kind, seconds, finished.isoformat()),
        )


def typical_seconds(kind: str) -> float | None:
    """Median duration of the latest finished jobs of a kind."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT seconds FROM job_durations WHERE kind = ? ORDER BY finished_at DESC LIMIT ?",
            (kind, KEEP),
        ).fetchall()
    return median(r[0] for r in rows) if rows else None
