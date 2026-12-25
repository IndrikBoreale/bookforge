"""Takes back what chapter texts did to the plot: from chapter `start` on, when those chapters
lose their text (a new variant in `app/variants`, a deleted chapter), or of one chapter that
is approved and tracked again (`tracking.py`)."""

import json
import sqlite3

from app.clock import now_iso
from app.outline.models import THREAD_ORDER, PlotThread, ThreadEvent, ThreadStatus
from app.outline.store import threads

_NO_LAST = 10**9  # Above every chapter number


def _reached(events: list[ThreadEvent]) -> ThreadStatus:
    return max((e.kind for e in events), key=THREAD_ORDER.__getitem__, default="opened")


def status_with(thread: PlotThread, kept: list[ThreadEvent]) -> ThreadStatus:
    """The status once only `kept` of its events are left. One that differs from what the
    events say was set by the author and stays; one that says the same cannot be told apart."""
    return _reached(kept) if thread.status == _reached(thread.events) else thread.status


def forget_chapter(conn: sqlite3.Connection, number: int) -> None:
    """The last chapter is deleted: what its approved text did to the plot goes. What the
    author entered, confirmed, set by hand or planned from the script stays."""
    trim_threads(conn, number, deleted=True)
    conn.execute(
        "DELETE FROM setups WHERE proposed = 1 AND tracked = 1 AND planted_chapter = ?", (number,)
    )
    _reopen_setups(conn, number, _NO_LAST)


def forget_tracking(conn: sqlite3.Connection, number: int) -> None:
    """The text of chapter `number` is read (again): what tracking recorded from it goes. Unlike
    `forget_chapter` this can be a chapter in the middle: setups that others paid off stay so."""
    for thread in threads.list(conn):
        left = untracked(thread, number)
        if left is None:
            threads.delete(conn, thread.id)
        elif left is not thread:
            threads.update(conn, thread.id, {"events": left.events, "status": left.status})
    _drop_dangling(conn)
    # Planned ones too: the text replaces them. Claude is not shown them and reports them as new
    conn.execute("DELETE FROM setups WHERE proposed = 1 AND planted_chapter = ?", (number,))
    _reopen_setups(conn, number, number)


def untracked(thread: PlotThread, number: int) -> PlotThread | None:
    """The thread without what tracking read from chapter `number`; None for a proposal that
    chapter opened. Events the author entered (without `auto`) stay."""
    kept = [e for e in thread.events if not (e.auto and e.chapter == number)]
    if len(kept) == len(thread.events):
        return thread
    first = thread.events[0]
    if thread.proposed and first.chapter == number and _opened_by_text(first):
        return None
    return thread.model_copy(update={"events": kept, "status": status_with(thread, kept)})


def _opened_by_text(first: ThreadEvent) -> bool:
    """Whether a thread with this first event was read from a text, not planned."""
    return first.auto and first.kind == "opened"


def _reopen_setups(conn: sqlite3.Connection, first: int, last: int) -> None:
    """Setups paid off in these chapters are open again. The number goes also where the author
    has changed the status since."""
    conn.execute(
        "UPDATE setups SET status = CASE status WHEN 'paid_off' THEN 'planted' ELSE status END,"
        " resolved_chapter = NULL, updated_at = ? WHERE resolved_chapter BETWEEN ? AND ?",
        (now_iso(), first, last),
    )


def _drop_dangling(conn: sqlite3.Connection) -> None:
    """Setups of a removed proposal no longer belong to a thread."""
    conn.execute(
        "UPDATE setups SET thread_id = NULL WHERE thread_id NOT IN (SELECT id FROM plot_threads)"
    )


def trim_threads(conn: sqlite3.Connection, start: int, *, deleted: bool = False) -> None:
    """Only what happens before `start` stays. For a `deleted` chapter also a status set by
    hand and a proposal that its text did not open, and the change is dated: adopting a variant
    looks at that. A new variant starts with the dates of its original."""
    for thread in threads.list(conn):
        kept = [e for e in thread.events if e.chapter < start]
        if len(kept) == len(thread.events):
            continue
        planned = deleted and not _opened_by_text(thread.events[0])
        if not kept and thread.proposed and not planned:
            conn.execute("DELETE FROM plot_threads WHERE id = ?", (thread.id,))
            continue
        status = status_with(thread, kept) if deleted else _reached(kept)
        events = json.dumps([e.model_dump() for e in kept], ensure_ascii=False)
        conn.execute(
            "UPDATE plot_threads SET events = ?, status = ?, updated_at = coalesce(?, updated_at)"
            " WHERE id = ?",
            (events, status, now_iso() if deleted else None, thread.id),
        )
    _drop_dangling(conn)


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
