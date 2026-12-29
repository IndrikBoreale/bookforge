"""Lets the series Bible follow the list of volumes: an entry begins with a book, whatever number
the book gets, and a description applies from its book on.

- A volume that leaves: what began with it begins with the next one, which also gets what the
  volume changed for the later ones. So the others go on seeing what they saw.
- A volume that is moved ahead of the book an entry began with keeps the entry if it
  had one of its own that became one with it (`beginning.py`); otherwise it no longer sees it.
- A volume that joins between others sees nothing that begins after it. What its archive says about
  its place and its own descriptions is in `Joining`.

The list in series.yaml decides, and writing it is the one step that counts. series.db notes the
list its numbers stand for; if that is another one, BookForge was stopped in between, and `settle`
catches up as soon as the database is opened."""

import functools
import json
import logging
import sqlite3
import threading
from collections.abc import Callable

from pydantic import BaseModel, Field

from app.clock import now_iso
from app.errors import conflict
from app.series import beginning
from app.series.db import connect
from app.series.models import Series

log = logging.getLogger(__name__)

# Around reading the list and changing it, and until the numbers have followed
lock = threading.RLock()


def locked[**P, T](change: Callable[P, T]) -> Callable[P, T]:
    """For what reads the place of a volume or an entry and then writes it."""

    @functools.wraps(change)
    def run(*args: P.args, **kwargs: P.kwargs) -> T:
        with lock:
            return change(*args, **kwargs)

    return run


class Description(BaseModel):
    entity_id: int
    description: str
    attributes: dict[str, str]
    # The volumes that have a description of their own in the archive
    volumes: list[str]


class Recap(BaseModel):
    summary: str
    generated: bool
    approved_chapters: int
    updated_at: str


class Joining(BaseModel):
    """What the archive of a volume that joins says, with the IDs the entries have here. It is
    noted before the list changes. Afterwards it says how to take the change back."""

    volume: str
    # How many volumes after it an entry begins; 0 and less: it sees the entry
    begins: dict[int, int] = Field(default_factory=dict)
    last: bool = False
    described: list[Description] = Field(default_factory=list)
    recap: Recap | None = None
    # Entries that stand for one the volume had of its own (`beginning.py`)
    held: list[int] = Field(default_factory=list)
    # Entries it only describes, but keeps
    describing: list[int] = Field(default_factory=list)
    # Marks the descriptions that were added
    at: str = Field(default_factory=now_iso)
    # Descriptions the next volume had only taken over (entry, time)
    returned: list[tuple[int, str]] = Field(default_factory=list)
    # The list and the numbers (entry, before, after) of the change
    before: list[str] = Field(default_factory=list)
    numbers: list[tuple[int, int, int]] = Field(default_factory=list)
    take_back: bool = False


def _place(old: list[str], new: list[str], number: int) -> int:
    """The new number of what begins with volume `number`. Numbers after the last volume stand for
    volumes that are still to come, and stay after it."""
    for volume in old[number - 1 :]:
        if volume in new:
            return new.index(volume) + 1
    last = max((new.index(v) + 1 for v in old if v in new), default=0)
    return last + max(number - len(old), 1)


def _noted(conn: sqlite3.Connection) -> Joining | None:
    row = conn.execute("SELECT joining FROM volume_order").fetchone()
    return Joining.model_validate_json(row[0]) if row and row[0] else None


def _numbers(conn: sqlite3.Connection) -> dict[int, int]:
    return {e: n for e, n in conn.execute("SELECT id, first_volume FROM entities")}


def _renumber(conn: sqlite3.Connection, numbers: dict[int, int]) -> None:
    conn.executemany(
        "UPDATE entities SET first_volume = ? WHERE id = ?", [(n, e) for e, n in numbers.items()]
    )


def follow(conn: sqlite3.Connection, volumes: list[str]) -> None:
    """The entries and descriptions stand for `volumes` from here on."""
    row = conn.execute("SELECT volumes FROM volume_order").fetchone()
    if row is None:
        conn.execute("INSERT INTO volume_order (id, volumes) VALUES (1, ?)", (json.dumps(volumes),))
        return
    old = json.loads(row["volumes"])
    if old == volumes:
        return
    joining = _noted(conn)
    if joining and joining.take_back:
        conn.executemany(  # The next volume takes them over again
            "UPDATE entity_overrides SET updated_at = ? WHERE entity_id = ? AND volume = ?"
            " AND updated_at = ?",
            [(at, entry, joining.volume, joining.at) for entry, at in joining.returned],
        )
        conn.execute("DELETE FROM entity_overrides WHERE updated_at = ?", (joining.at,))
    before = _numbers(conn)
    after = {e: _place(old, volumes, n) for e, n in before.items()}
    if joining and joining.take_back and volumes == joining.before:
        after |= {e: was for e, was, became in joining.numbers if before.get(e) == became}
    _renumber(conn, after)
    for gone in reversed([v for v in old if v not in volumes]):
        heir = next((v for v in old[old.index(gone) :] if v in volumes), None)
        if heir:  # A description of its own is the newer one there
            conn.execute(
                "UPDATE OR IGNORE entity_overrides SET volume = ? WHERE volume = ?", (heir, gone)
            )
        conn.execute("DELETE FROM entity_overrides WHERE volume = ?", (gone,))
        conn.execute("DELETE FROM volume_summaries WHERE volume = ?", (gone,))
        conn.execute("DELETE FROM entity_holders WHERE volume = ?", (gone,))
    if joining and not joining.take_back and joining.volume in set(volumes) - set(old):
        _describe(conn, joining, volumes)
        joining.before = old
        joining.numbers = [(e, before[e], n) for e, n in _numbers(conn).items()]
    else:
        joining = None
    if set(old) == set(volumes):
        beginning.follow_holders(conn, old, volumes)
    conn.execute(
        "UPDATE volume_order SET volumes = ?, joining = ?",
        (json.dumps(volumes), joining and joining.model_dump_json()),
    )


def _describe(conn: sqlite3.Connection, joining: Joining, volumes: list[str]) -> None:
    """Gives the new volume what is its own, as far as no other volume sees a difference."""
    from app.series import bible

    number = volumes.index(joining.volume) + 1
    following = volumes[number] if number < len(volumes) else None
    own = {d.entity_id: d for d in joining.described}

    def override(entity_id: int, volume: str, text: str, attributes: dict[str, str]) -> None:
        conn.execute(
            "INSERT OR REPLACE INTO entity_overrides (entity_id, volume, description, attributes,"
            " updated_at) VALUES (?, ?, ?, ?, ?)",
            (entity_id, volume, text, json.dumps(attributes, ensure_ascii=False), joining.at),
        )

    # Left by a version that kept what a volume outside of the list had changed
    conn.execute("DELETE FROM entity_overrides WHERE volume = ?", (joining.volume,))
    for entry in bible._all(conn):
        # Only where no other volume here sees a difference: its archive decides
        begins = joining.begins.get(entry.id)
        if begins is not None and begins <= 0 and entry.first_volume == number + 1:
            _renumber(conn, {entry.id: number})
        elif begins and begins > 0 and not following:
            # For a volume still to come. It moved up by one when this one left
            moved_up = number + (begins if joining.last else 1) - 1
            if entry.first_volume in (moved_up, number):
                _renumber(conn, {entry.id: entry.first_volume + 1})
        if (mine := own.get(entry.id)) is None:
            continue
        if following:
            seen = bible.as_seen(entry, volumes, following)
            changed = {**entry.attributes, **mine.attributes}
            same = (seen.description, seen.attributes) == (mine.description, changed)
            if same and seen.override_from == following and following not in mine.volumes:
                [taken] = [o for o in entry.overrides if o.volume == following]
                conn.execute(
                    "DELETE FROM entity_overrides WHERE entity_id = ? AND volume = ?",
                    (entry.id, following),
                )
                joining.returned.append((entry.id, taken.updated_at.isoformat()))
            elif not same and seen.override_from != following:
                kept = next((o for o in entry.overrides if o.volume == seen.override_from), None)
                override(entry.id, following, seen.description, kept.attributes if kept else {})
        override(entry.id, joining.volume, mine.description, mine.attributes)
    for entity_id in joining.held:
        beginning.hold(conn, entity_id, joining.volume)
    for entity_id in joining.describing:
        beginning.hold(conn, entity_id, joining.volume, described=True)
    if joining.recap:
        conn.execute(
            "INSERT OR IGNORE INTO volume_summaries (volume, summary, generated,"
            " approved_chapters, updated_at) VALUES (:volume, :summary, :generated,"
            " :approved_chapters, :updated_at)",
            {"volume": joining.volume, **joining.recap.model_dump()},
        )


def settle(conn: sqlite3.Connection, slug: str) -> None:
    """Catches up with a list that changed without the numbers."""
    from app.series import store

    def behind() -> list[str] | None:
        series = store._read(store.series_root() / slug)
        row = conn.execute("SELECT volumes FROM volume_order").fetchone()
        done = series is None or (row and json.loads(row["volumes"]) == series.volumes)
        return None if done else series.volumes

    if behind() is None:
        return
    with lock:  # Another request may be at it right now
        if (volumes := behind()) is not None:
            follow(conn, volumes)
            conn.commit()


def reorder(series: Series, updated: Series, joining: Joining | None = None) -> None:
    """Stores `updated`, which has another list of volumes than `series`. It is there as a whole
    or, after an error, not at all."""
    from app.series import store

    with lock:
        if store.get_series(series.slug).volumes != series.volumes:
            raise conflict("series.volumes_mismatch")
        with connect(series.slug) as conn:
            note = joining and joining.model_dump_json()
            conn.execute("UPDATE volume_order SET joining = ?", (note,))
        try:
            with connect(series.slug) as conn:
                follow(conn, updated.volumes)
                store._write(updated)
        except Exception:
            try:
                store._write(series)
            except Exception:
                if store.get_series(series.slug).volumes == updated.volumes:
                    log.exception("The numbers of %s follow the next time", series.slug)
                    return
            raise


def take_back(series: Series, volume: str) -> None:
    """`volume` joined by an import that was not finished: the series is as before."""
    with lock:
        with connect(series.slug) as conn:
            joining = _noted(conn)
        joining = joining if joining and joining.volume == volume else None
        if joining:
            joining.take_back = True
        volumes = [v for v in series.volumes if v != volume]
        reorder(series, series.model_copy(update={"volumes": volumes}), joining)
