"""Takes back what chapter texts did to the plot: from chapter `start` on, when those chapters
lose their text (a new variant in `app/variants`, a deleted chapter), or of one chapter that
is approved and tracked again (`tracking.py`)."""

import json
import sqlite3
from collections.abc import Iterable

from app.clock import now_iso
from app.outline.models import THREAD_ORDER, PlotThread, Setup, ThreadEvent, ThreadStatus
from app.outline.store import setups, threads

_NO_LAST = 10**9  # Above every chapter number


def reached(kinds: Iterable[ThreadStatus]) -> ThreadStatus:
    """The status that events of these kinds lead to."""
    return max(kinds, key=THREAD_ORDER.__getitem__, default="opened")


def status_with(thread: PlotThread, kept: list[ThreadEvent]) -> ThreadStatus:
    """The status once only `kept` of its events are left. One that differs from what the
    events say was set by the author and stays; one that says the same cannot be told apart."""
    by_hand = thread.status != reached(e.kind for e in thread.events)
    return thread.status if by_hand else reached(e.kind for e in kept)


def forget_chapter(conn: sqlite3.Connection, number: int) -> None:
    """The last chapter is deleted: what its approved text did to the plot goes. What the
    author entered, confirmed, set by hand or planned from the script stays."""
    now = now_iso()
    trim_threads(conn, number, now)
    trim_setups(conn, number, number, now)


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
    for setup in setups.list(conn):
        if setup.planted_chapter == number and replaced(setup, number):
            setups.delete(conn, setup.id)
    _reopen_setups(conn, number, number, now_iso())


def untracked(thread: PlotThread, number: int) -> PlotThread | None:
    """The thread without what tracking read from chapter `number`; None for a proposal that
    chapter opened and nothing else went on with (#457). Events the author entered (without
    `auto`) stay."""
    kept = [e for e in thread.events if not (e.auto and e.chapter == number)]
    if len(kept) == len(thread.events):
        return thread
    first = thread.events[0]
    if not kept and thread.proposed and _opened_by_text(first):
        return None
    return thread.model_copy(update={"events": kept, "status": status_with(thread, kept)})


def replaced(setup: Setup, number: int) -> bool:
    """Whether the new text of chapter `number` replaces a setup planted there: an unconfirmed
    one, also if it was planned from the script, because Claude is not shown it and reports it as
    new. One that another chapter paid off stays (#457)."""
    return setup.proposed and setup.resolved_chapter in (None, number)


def _opened_by_text(first: ThreadEvent) -> bool:
    """Whether a thread with this first event was read from a text, not planned."""
    return first.auto and first.kind == "opened"


def _reopen_setups(conn: sqlite3.Connection, first: int, last: int, now: str | None) -> None:
    """Setups paid off in these chapters are open again. The number goes also where the author
    has changed the status since."""
    conn.execute(
        "UPDATE setups SET status = CASE status WHEN 'paid_off' THEN 'planted' ELSE status END,"
        " resolved_chapter = NULL, updated_at = coalesce(?, updated_at)"
        " WHERE resolved_chapter BETWEEN ? AND ?",
        (now, first, last),
    )


def _drop_dangling(conn: sqlite3.Connection) -> None:
    """Setups of a removed proposal no longer belong to a thread."""
    conn.execute(
        "UPDATE setups SET thread_id = NULL WHERE thread_id NOT IN (SELECT id FROM plot_threads)"
    )


# `now` in both: the new `updated_at`, which tells an adoption what the original changed. Without
# one the dates stay: a new variant starts with those of its original.


def trim_threads(conn: sqlite3.Connection, start: int, now: str | None = None) -> None:
    """Only what happens before `start` stays, and with it a status set by hand and a proposal
    that no text opened."""
    for thread in threads.list(conn):
        kept = [e for e in thread.events if e.chapter < start]
        if len(kept) == len(thread.events):
            continue
        if not kept and thread.proposed and _opened_by_text(thread.events[0]):
            conn.execute("DELETE FROM plot_threads WHERE id = ?", (thread.id,))
            continue
        events = json.dumps([e.model_dump() for e in kept], ensure_ascii=False)
        conn.execute(
            "UPDATE plot_threads SET events = ?, status = ?, updated_at = coalesce(?, updated_at)"
            " WHERE id = ?",
            (events, status_with(thread, kept), now, thread.id),
        )
    _drop_dangling(conn)


def trim_setups(conn: sqlite3.Connection, start: int, written: int, now: str | None = None) -> None:
    """Proposals read from a text that goes (up to chapter `written`) go with it; one the author
    moved to a later chapter stays, like everything planned. What was paid off is open again."""
    conn.execute(
        "DELETE FROM setups WHERE proposed = 1 AND tracked = 1 AND planted_chapter BETWEEN ? AND ?",
        (start, written),
    )
    _reopen_setups(conn, start, _NO_LAST, now)
