"""Batch API jobs in project.db tables (translation_jobs, autofix_jobs, beta_jobs).

A poll may arrive while another one is still taking over results (two tabs, a slow
network). `claimed` lets exactly one of them work on the job; the others return the job
as it is. A claim older than `CLAIM_TIMEOUT` (crashed process) can be taken over."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from app.clock import now_iso
from app.projects.db import connect

CLAIM_TIMEOUT = timedelta(minutes=15)
TABLES = ("translation_jobs", "autofix_jobs", "beta_jobs")


def _table(table: str) -> str:
    if table not in TABLES:
        raise ValueError(table)
    return table


def latest_row(slug: str, table: str) -> sqlite3.Row | None:
    with connect(slug) as conn:
        return conn.execute(f"SELECT * FROM {_table(table)} ORDER BY id DESC LIMIT 1").fetchone()


def claim(slug: str, table: str, job_id: int) -> bool:
    """Mark the running job as being worked on; False if another poll holds it."""
    stale = (datetime.now(UTC) - CLAIM_TIMEOUT).isoformat()
    with connect(slug) as conn:
        cur = conn.execute(
            f"UPDATE {_table(table)} SET claimed_at = ? WHERE id = ? AND status = 'in_progress'"
            " AND (claimed_at IS NULL OR claimed_at < ?)",
            (now_iso(), job_id, stale),
        )
    return cur.rowcount == 1


def release(slug: str, table: str, job_id: int) -> None:
    with connect(slug) as conn:
        conn.execute(f"UPDATE {_table(table)} SET claimed_at = NULL WHERE id = ?", (job_id,))


@contextmanager
def claimed(slug: str, table: str, job_id: int) -> Iterator[bool]:
    """Yields whether this caller holds the job; releases the claim afterwards."""
    if not claim(slug, table, job_id):
        yield False
        return
    try:
        yield True
    finally:
        release(slug, table, job_id)
