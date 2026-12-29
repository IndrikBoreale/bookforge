"""An entry of the series Bible begins with an earlier volume than before: that volume has it too.
Every other volume goes on seeing what it saw."""

import json
import sqlite3

from app.bible.models import Entity
from app.clock import now_iso
from app.series.db import connect
from app.series.models import SeriesEntity


def describe(
    conn: sqlite3.Connection,
    entity_id: int,
    volume: str,
    description: str,
    attributes: dict[str, str],
    *,
    replace: bool = True,
) -> None:
    """`replace=False` keeps a description the volume has already."""
    conn.execute(
        f"INSERT OR {'REPLACE' if replace else 'IGNORE'} INTO entity_overrides"
        " (entity_id, volume, description, attributes, updated_at) VALUES (?, ?, ?, ?, ?)",
        (entity_id, volume, description, json.dumps(attributes, ensure_ascii=False), now_iso()),
    )


def change(conn: sqlite3.Connection, entity_id: int, **values: str | int) -> None:
    sets = ", ".join(f"{column} = ?" for column in [*values, "updated_at"])
    conn.execute(
        f"UPDATE entities SET {sets} WHERE id = ?", (*values.values(), now_iso(), entity_id)
    )


def begin_with(
    conn: sqlite3.Connection,
    entry: SeriesEntity,
    volumes: list[str],
    number: int,
    description: str,
    attributes: dict[str, str],
) -> None:
    """The entry begins with volume `number`, as described here. What it said before moves to the
    volume it began with, so the earlier one learns nothing from the later ones."""
    for own in entry.overrides:
        describe(
            conn, entry.id, own.volume, own.description, {**entry.attributes, **own.attributes}
        )
    began = volumes[entry.first_volume - 1]
    describe(conn, entry.id, began, entry.description, entry.attributes, replace=False)
    change(
        conn,
        entry.id,
        first_volume=number,
        description=description,
        attributes=json.dumps(attributes, ensure_ascii=False),
    )
    hold(conn, entry.id, began)


def hold(conn: sqlite3.Connection, entity_id: int, *volumes: str) -> None:
    """The entry stands for one these volumes had of their own: it stays visible there."""
    conn.executemany(
        "INSERT OR IGNORE INTO entity_holders (entity_id, volume) VALUES (?, ?)",
        [(entity_id, volume) for volume in volumes],
    )


def release(conn: sqlite3.Connection, entity_id: int) -> None:
    """The author chose the volume the entry begins with: those before it no longer hold it."""
    row = conn.execute("SELECT volumes FROM volume_order").fetchone()
    [first] = conn.execute(
        "SELECT first_volume FROM entities WHERE id = ?", (entity_id,)
    ).fetchone()
    before = json.loads(row["volumes"])[: first - 1] if row else []
    conn.executemany(
        "DELETE FROM entity_holders WHERE entity_id = ? AND volume = ?",
        [(entity_id, volume) for volume in before],
    )


def held(series: str, volume: str) -> set[int]:
    """The entries of the series that stand for one the volume had of its own."""
    with connect(series) as conn:
        rows = conn.execute("SELECT entity_id FROM entity_holders WHERE volume = ?", (volume,))
        return {entity_id for (entity_id,) in rows}


def joined(held_ids: set[int], entries: list[SeriesEntity], own: list[Entity]) -> set[int]:
    """Of the entries a volume holds, those that took the place of one in its Bible (`own`). One it
    only describes does not: an entry of its own with that name may stand beside it."""
    names = {n.casefold() for e in own for n in [e.name, *e.aliases]}
    return {
        e.id
        for e in entries
        if e.id in held_ids and not names & {n.casefold() for n in [e.name, *e.aliases]}
    }


def follow_holders(conn: sqlite3.Connection, old: list[str], volumes: list[str]) -> None:
    """After the volumes got another order: a volume that now stands before the one an entry began
    with keeps the entry if it had one of its own for it, and both see what they saw."""
    from app.series import bible

    holders: dict[int, list[str]] = {}
    for entity_id, volume in conn.execute("SELECT entity_id, volume FROM entity_holders"):
        holders.setdefault(entity_id, []).append(volume)
    for entry in bible._all(conn):
        places = [volumes.index(v) + 1 for v in holders.get(entry.id, []) if v in volumes]
        first = min(places, default=entry.first_volume)
        if first >= entry.first_volume or entry.first_volume > len(volumes):
            continue
        volume = volumes[first - 1]
        seen = bible.as_seen(entry, old, volume)
        if seen.attributes.keys() <= entry.attributes.keys():
            # Its description becomes the entry's own, so changes the author makes there show
            begin_with(conn, entry, volumes, first, seen.description, seen.attributes)
            conn.execute(
                "DELETE FROM entity_overrides WHERE entity_id = ? AND volume = ?",
                (entry.id, volume),
            )
            continue
        # The other volumes would learn attributes only this one has
        began = volumes[entry.first_volume - 1]
        applied = next((o for o in entry.overrides if o.volume == seen.override_from), None)
        own = applied.attributes if applied else {}
        describe(conn, entry.id, volume, seen.description, own, replace=False)
        describe(conn, entry.id, began, entry.description, {}, replace=False)
        hold(conn, entry.id, began)
        change(conn, entry.id, first_volume=first)
