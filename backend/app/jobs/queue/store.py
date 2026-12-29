"""The queue in the global database (table job_queue)."""

import sqlite3

from app.clock import now_iso
from app.db import connect
from app.errors import conflict
from app.jobs.queue.models import QueuedTask
from app.table import Table

_items = Table(
    "job_queue",
    QueuedTask,
    json_fields=("result", "error"),
    bool_fields=("budget_confirmed",),
    not_found_code="queue.not_found",
    connect=lambda _key: connect(),
)
DB = ""  # `Table` asks for a database key; the queue is global


def get(item_id: int) -> QueuedTask:
    return _items.get(DB, item_id)


def all_items() -> list[QueuedTask]:
    return _items.list(DB, order="position, id")


def waiting() -> list[QueuedTask]:
    return _items.list(DB, "status = 'waiting'", order="position, id")


def active(project: str) -> list[QueuedTask]:
    """What waits or runs for a project."""
    return _items.list(DB, "project = ? AND status IN ('waiting', 'running')", (project,))


def add(
    kind: str, project: str, chapter: int | None, action: str, budget_confirmed: bool
) -> QueuedTask:
    """Puts a task at the end; replaces how the same task ended before."""
    same = (project, kind, chapter or 0)
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        where = "project = ? AND kind = ? AND COALESCE(chapter, 0) = ?"
        ended = "status NOT IN ('waiting', 'running')"
        conn.execute(f"DELETE FROM job_queue WHERE {where} AND {ended}", same)
        last = conn.execute("SELECT COALESCE(MAX(position), 0) FROM job_queue").fetchone()[0]
        values = {
            "kind": kind,
            "project": project,
            "chapter": chapter,
            "status": "waiting",
            "position": last + 1,
            "action": action,
            "budget_confirmed": budget_confirmed,
        }
        try:
            return _items.insert(conn, values)
        except sqlite3.IntegrityError:  # idx_job_queue_active
            raise conflict("queue.already_queued") from None


def claim(item_id: int) -> bool:
    """Waiting to running; False if the author removed the item meanwhile."""
    with connect() as conn:
        cur = conn.execute(
            "UPDATE job_queue SET status = 'running', started_at = ?"
            " WHERE id = ? AND status = 'waiting'",
            (now_iso(), item_id),
        )
        return cur.rowcount == 1


def _after_run(item_id: int, changes: dict) -> None:
    """The item may be gone by now, with its project: then there is nothing to store."""
    with connect() as conn:
        if _items.find(conn, item_id):
            _items.update(conn, item_id, changes)


def wait_again(item_id: int) -> None:
    _after_run(item_id, {"status": "waiting", "started_at": None})


def finish(
    item_id: int, status: str, *, result: dict | None = None, error: dict | None = None
) -> None:
    changes = {"status": status, "result": result, "error": error, "finished_at": now_iso()}
    _after_run(item_id, changes)


def interrupt_running() -> None:
    with connect() as conn:
        conn.execute(
            "UPDATE job_queue SET status = 'interrupted', finished_at = ? WHERE status = 'running'",
            (now_iso(),),
        )


def remove(item_id: int) -> None:
    """Takes a waiting item out, or an ended one off the list."""
    with connect() as conn:
        cur = conn.execute("DELETE FROM job_queue WHERE id = ? AND status != 'running'", (item_id,))
        if not cur.rowcount:
            _items.get(conn, item_id)  # 404 if it is gone
            raise conflict("queue.already_started")


def discard(item_ids: list[int]) -> None:
    with connect() as conn:
        conn.executemany("DELETE FROM job_queue WHERE id = ?", [(i,) for i in item_ids])


def reorder(ids: list[int]) -> None:
    """Waiting items in the order of `ids`. What started or went meanwhile is left out, what was
    added meanwhile stays behind them."""
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        rows = conn.execute(
            "SELECT id, position FROM job_queue WHERE status = 'waiting' ORDER BY position, id"
        ).fetchall()
        known = [row["id"] for row in rows]
        wanted = [i for i in dict.fromkeys(ids) if i in known]
        order = wanted + [i for i in known if i not in wanted]
        slots = [row["position"] for row in rows]
        conn.executemany(
            "UPDATE job_queue SET position = ? WHERE id = ?", list(zip(slots, order, strict=True))
        )
