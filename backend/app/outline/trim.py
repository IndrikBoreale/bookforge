"""Takes the plot back to what the chapters before `start` did, when the chapters from there
on lose their text."""

import json
import sqlite3

from app.outline.models import THREAD_ORDER
from app.outline.store import threads


def trim_threads(conn: sqlite3.Connection, start: int) -> None:
    """Only what happens before `start` stays."""
    for thread in threads.list(conn):
        kept = [e for e in thread.events if e.chapter < start]
        if len(kept) == len(thread.events):
            continue
        if not kept and thread.proposed:
            conn.execute("DELETE FROM plot_threads WHERE id = ?", (thread.id,))
            continue
        status = max((e.kind for e in kept), key=THREAD_ORDER.__getitem__, default="opened")
        events = json.dumps([e.model_dump() for e in kept], ensure_ascii=False)
        conn.execute(
            "UPDATE plot_threads SET events = ?, status = ? WHERE id = ?",
            (events, status, thread.id),
        )
    # Setups of a removed proposal no longer belong to a thread
    conn.execute(
        "UPDATE setups SET thread_id = NULL WHERE thread_id NOT IN (SELECT id FROM plot_threads)"
    )


def trim_setups(conn: sqlite3.Connection, start: int, written: int) -> None:
    """A setup planted from the branch on is planned again by itself: its chapter has no text.
    Only proposals read from a replaced text go, planned ones lie after the last text."""
    conn.execute(
        "DELETE FROM setups WHERE proposed = 1 AND planted_chapter BETWEEN ? AND ?",
        (start, written),
    )
    conn.execute(
        "UPDATE setups SET status = 'planted', resolved_chapter = NULL"
        " WHERE status = 'paid_off' AND resolved_chapter >= ?",
        (start,),
    )
