"""Batch API jobs in project.db tables (translation_jobs, autofix_jobs, beta_jobs).

A poll may arrive while another one is still taking over results (two tabs, a slow
network). `claimed` lets exactly one of them work on the job; the others return the job
as it is. A claim older than `CLAIM_TIMEOUT` (crashed process) can be taken over, so what is
done under it must be short: repeats of refused parts run outside (llm/batch_repeat.py).

`BatchJob` bundles the cycle every such feature repeats: read the latest row, insert and
update rows with JSON columns, `poll` (claim, advance, read again), and what keeps a batch from
being paid twice: `starting` (one start at a time) and `resume` (a lost batch the API has again)."""

import json
import logging
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel

from app.busy import Busy
from app.clock import now_iso
from app.db import row_to_dict
from app.errors import AppError, conflict
from app.llm import batch_calls
from app.llm import client as llm
from app.projects.db import connect

log = logging.getLogger(__name__)

CLAIM_TIMEOUT = timedelta(minutes=15)
TABLES = ("translation_jobs", "autofix_jobs", "beta_jobs")


def _table(table: str) -> str:
    if table not in TABLES:
        raise ValueError(table)
    return table


def latest_row(slug: str, table: str) -> sqlite3.Row | None:
    with connect(slug) as conn:
        return conn.execute(f"SELECT * FROM {_table(table)} ORDER BY id DESC LIMIT 1").fetchone()


def claim(slug: str, table: str, job_id: int) -> str | None:
    """Mark the running job as being worked on; what `release` needs, or None if another poll
    holds it."""
    mine = now_iso()
    stale = (datetime.now(UTC) - CLAIM_TIMEOUT).isoformat()
    with connect(slug) as conn:
        cur = conn.execute(
            f"UPDATE {_table(table)} SET claimed_at = ? WHERE id = ? AND status = 'in_progress'"
            " AND (claimed_at IS NULL OR claimed_at < ?)",
            (mine, job_id, stale),
        )
    return mine if cur.rowcount == 1 else None


def release(slug: str, table: str, job_id: int, mine: str) -> None:
    """Gives up the claim `mine`; one that another poll has taken over since stays."""
    with connect(slug) as conn:
        conn.execute(
            f"UPDATE {_table(table)} SET claimed_at = NULL WHERE id = ? AND claimed_at = ?",
            (job_id, mine),
        )


@contextmanager
def claimed(slug: str, table: str, job_id: int) -> Iterator[bool]:
    """Yields whether this caller holds the job; releases the claim afterwards."""
    mine = claim(slug, table, job_id)
    try:
        yield mine is not None
    finally:
        if mine is not None:
            release(slug, table, job_id, mine)


class BatchJob[M: BaseModel]:
    """One feature's job table: `latest` as model, `row` as dict, `insert`, `update`, `poll`."""

    def __init__(
        self,
        table: str,
        model: type[M],
        json_fields: tuple[str, ...],
        load: Callable[[dict], dict] = lambda data: data,
    ) -> None:
        self.table = _table(table)
        self.model = model
        self.json_fields = json_fields
        self.load = load
        self.starts = Busy()

    def row(self, slug: str, job_id: int | None = None) -> dict | None:
        """The job's row with JSON columns decoded; the latest one without `job_id`."""
        if job_id is None:
            row = latest_row(slug, self.table)
        else:
            with connect(slug) as conn:
                sql = f"SELECT * FROM {self.table} WHERE id = ?"
                row = conn.execute(sql, (job_id,)).fetchone()
        return row_to_dict(row, json_fields=self.json_fields) if row else None

    def latest(self, slug: str) -> M | None:
        row = self.row(slug)
        return self.model.model_validate(self.load(row)) if row else None

    def _values(self, fields: dict) -> dict:
        return {
            k: json.dumps(v, ensure_ascii=False) if k in self.json_fields else v
            for k, v in fields.items()
        }

    def insert(self, slug: str, **fields) -> None:
        """A new running job; `created_at` is now."""
        values = self._values({"status": "in_progress", "created_at": now_iso()} | fields)
        names = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        with connect(slug) as conn:
            sql = f"INSERT INTO {self.table} ({names}) VALUES ({marks})"
            conn.execute(sql, tuple(values.values()))

    def update(self, slug: str, job_id: int, **fields) -> None:
        values = self._values(fields)
        assignments = ", ".join(f"{k} = ?" for k in values)
        with connect(slug) as conn:
            sql = f"UPDATE {self.table} SET {assignments} WHERE id = ?"
            conn.execute(sql, (*values.values(), job_id))

    def close(self, slug: str, job_id: int, status: str, **fields) -> None:
        """Store a batch status; a job that is over gets its `finished_at`."""
        finished = None if status == "in_progress" else now_iso()
        self.update(slug, job_id, status=status, finished_at=finished, **fields)

    @contextmanager
    def starting(self, slug: str, code: str) -> Iterator[None]:
        """Around everything from the first check to the stored job. The conflict `code` if a job
        runs or another request is starting one: both would pay."""
        with self.starts.guard(slug, code):
            row = self.row(slug)
            if row is not None and row["status"] == "in_progress":
                raise conflict(code)
            yield

    def resume(self, slug: str, job_id: int, batch_id: str, **fields) -> bool:
        """Lets a job whose batch was lost go on if the API has the batch now."""
        if not llm.batch_is_there(batch_id):
            return False
        self.update(slug, job_id, status="in_progress", finished_at=None, **fields)
        return True

    def poll(
        self,
        slug: str,
        advance: Callable[[str, dict], None],
        give_up: Callable[[str, dict, str], None],
    ) -> M | None:
        """Advance the latest running job once if no other poll holds it; then its state.
        `give_up` ends the job as failed, with the error code: the API has lost its batch."""
        row = self.row(slug)
        if row is None or row["status"] != "in_progress":
            return self.model.model_validate(self.load(row)) if row else None
        with claimed(slug, self.table, row["id"]) as mine:
            if mine:
                try:
                    advance(slug, row)
                except AppError as exc:
                    if not batch_calls.is_lost(exc):
                        raise
                    code = exc.detail["code"]
                    log.warning(
                        "Batch of job %s in %s of %s: %s", row["id"], self.table, slug, code
                    )
                    give_up(slug, row, code)
        return self.latest(slug)
