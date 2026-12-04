"""Claim marker of translation and fix-queue batch jobs, so two polls never take over the
same ended batch twice (the pattern of beta_jobs)."""

import sqlite3

from app.migrations import add_column


def up(conn: sqlite3.Connection) -> None:
    add_column(conn, "translation_jobs", "claimed_at", "TEXT")
    add_column(conn, "autofix_jobs", "claimed_at", "TEXT")
