"""Takes the plot back to what the chapters before `start` did, when the chapters from there
on lose their text: for a new variant (`app/variants`) and for a deleted chapter."""

import json
import sqlite3

from app.outline.models import THREAD_ORDER, PlotThread, ThreadEvent, ThreadStatus
from app.outline.store import threads


def _reached(events: list[ThreadEvent]) -> ThreadStatus:
    return max((e.kind for e in events), key=THREAD_ORDER.__getitem__, default="opened")


def status_with(thread: PlotThread, kept: list[ThreadEvent]) -> ThreadStatus:
    """The status once only `kept` of its events are left. One that does not come from the
    events was set by the author and stays."""
    return _reached(kept) if thread.status == _reached(thread.events) else thread.status


def forget_chapter(conn: sqlite3.Connection, number: int) -> None:
    """The last chapter is deleted: what its text did to the plot goes. What the author
    entered, confirmed, set by hand or planned from the script stays."""
    trim_threads(conn, number, only_from_text=True)
    conn.execute(
        "DELETE FROM setups WHERE proposed = 1 AND tracked = 1 AND planted_chapter >= ?",
        (number,),
    )
    reopen_setups(conn, number)
    # Also where the author has changed the status since
    conn.execute("UPDATE setups SET resolved_chapter = NULL WHERE resolved_chapter >= ?", (number,))


def trim_threads(conn: sqlite3.Connection, start: int, *, only_from_text: bool = False) -> None:
    """Only what happens before `start` stays. `only_from_text`: a status set by hand
    stays, and so does a proposal that the text only developed, because it was planned from the
    script."""
    for thread in threads.list(conn):
        kept = [e for e in thread.events if e.chapter < start]
        if len(kept) == len(thread.events):
            continue
        planned = only_from_text and thread.events[0].kind != "opened"
        if not kept and thread.proposed and not planned:
            conn.execute("DELETE FROM plot_threads WHERE id = ?", (thread.id,))
            continue
        status = status_with(thread, kept) if only_from_text else _reached(kept)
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
    reopen_setups(conn, start)


def reopen_setups(conn: sqlite3.Connection, start: int) -> None:
    conn.execute(
        "UPDATE setups SET status = 'planted', resolved_chapter = NULL"
        " WHERE status = 'paid_off' AND resolved_chapter >= ?",
        (start,),
    )
