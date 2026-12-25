"""What becomes of rows both versions of a book may have changed since the branch, when a plot
variant (M31) is adopted: Story Bible, plot threads, setups and beta personas.

Rows are plain dicts of the current schema. `updated_at` and `created_at` tell what changed:
creating a variant copies them, and the same ID means the same row in both versions."""

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from app.backup.series_ids import free_name
from app.outline.models import ThreadStatus
from app.outline.trim import reached
from app.series.models import SeriesEntity

type Rows = dict[int, dict]


def read(conn: sqlite3.Connection, table: str) -> Rows:
    return {row["id"]: dict(row) for row in conn.execute(f"SELECT * FROM {table} ORDER BY id")}


@dataclass
class Since:
    """What happened to a row after the branch."""

    branch: datetime

    def changed(self, row: dict) -> bool:
        return datetime.fromisoformat(row["updated_at"]) > self.branch

    def added(self, row: dict) -> bool:
        return datetime.fromisoformat(row["created_at"]) > self.branch


def merge_rows(ours: Rows, theirs: Rows, since: Since) -> tuple[Rows, Rows]:
    """The rows that stay, from the variant (`theirs`) and from the original (`ours`): the side
    that changed a row wins, the variant if both did. Deleting a row is a change too."""
    variant = {
        i: row
        for i, row in theirs.items()
        if since.changed(row) or (i not in ours and since.added(row))
    }
    original = {
        i: row for i, row in ours.items() if i not in variant and (i in theirs or since.added(row))
    }
    return variant, original


# --- Story Bible --------------------------------------------------------------------


@dataclass
class MergedBible:
    rows: list[dict] = field(default_factory=list)
    # Entries that go on under another ID: the variant's, then the original's own
    variant_ids: dict[int, int] = field(default_factory=dict)
    original_ids: dict[int, int] = field(default_factory=dict)
    # Names: entries the original loses, and entries whose changes in the variant give way to the
    # series entry they become
    dropped: list[str] = field(default_factory=list)
    joined: list[str] = field(default_factory=list)


def _key(name: str, type: str) -> tuple[str, str]:
    return name.casefold(), type


def _names(row: dict) -> list[str]:
    return [row["name"], *json.loads(row["aliases"])]


def merge_bible(
    ours: Rows,
    theirs: Rows,
    since: Since,
    start: int,
    *,
    used_before: set[int],
    used_from: set[int],
    promoted: list[SeriesEntity],
) -> MergedBible:
    """`used_before`: entries the original's chapters before `start` refer to; `used_from`:
    those the variant's chapters from `start` on do. `promoted`: entries the original moved to
    its series after the branch."""
    result = MergedBible()
    in_series = {_key(e.name, e.type): e.id for e in promoted}
    own: Rows = {}
    for i, row in theirs.items():
        if entry := in_series.get(_key(row["name"], row["type"])):
            result.variant_ids[i] = -entry
            if since.changed(row):
                result.joined.append(row["name"])
        else:
            own[i] = row
    variant, original = merge_rows(ours, own, since)
    # The original deleted it, but the new turn needs it
    variant |= {i: r for i, r in own.items() if i not in ours and i in used_from}
    original = {
        i: row
        for i, row in original.items()
        if i in own or i in used_before or (row["first_chapter"] or 0) < start
    }

    taken = {n.casefold() for e in promoted for n in [e.name, *e.aliases]}
    placed: dict[tuple[str, str], int] = {}
    for i, row in [*variant.items(), *original.items()]:
        key = _key(row["name"], row["type"])
        if key in placed and i not in own:
            continue  # the same entry, added in both versions
        name = free_name(row["name"], taken)
        aliases = [a for a in _names(row)[1:] if a.casefold() not in taken]
        taken |= {n.casefold() for n in [name, *aliases]}
        placed[key] = i
        aliases_json = json.dumps(aliases, ensure_ascii=False)
        result.rows.append(row | {"name": name, "aliases": aliases_json})
    kept = {row["id"] for row in result.rows}
    for i, row in ours.items():
        if i in kept:
            continue
        if other := placed.get(_key(row["name"], row["type"])) or result.variant_ids.get(i):
            result.original_ids[i] = other
        elif row["status"] == "confirmed":
            result.dropped.append(row["name"])
    return result


# --- Plot threads and setups ----------------------------------------------------------


def merge_threads(ours: Rows, theirs: Rows, since: Since, start: int) -> Iterable[dict]:
    """The variant's threads. What happens in the chapters before `start` is the original's:
    `ours` holds only that (`trim.trim_threads`)."""
    result = dict(theirs)
    for i, row in ours.items():
        events = json.loads(row["events"])
        if i not in theirs:
            planned = row["planned_open_chapter"]
            if since.added(row) and (events or (planned and planned < start)):
                result[i] = row
        elif since.changed(row):
            other = theirs[i]
            had = json.loads(other["events"])
            events += [e for e in had if e["chapter"] >= start]
            result[i] = other | {
                "events": json.dumps(events, ensure_ascii=False),
                "status": _merged_status(other["status"], had, events),
            }
    return result.values()


def _merged_status(status: ThreadStatus, had: list[dict], events: list[dict]) -> ThreadStatus:
    """The variant's thread had `status` with the events `had` and goes on with `events`. One set
    by hand stays (as in `trim.status_with`), unless the original's chapters add something. The
    original's own status does not count: it may come from the turn that goes."""
    if status == reached(e["kind"] for e in had):
        return reached(e["kind"] for e in events)
    known = {(e["chapter"], e["kind"]) for e in had}
    return reached([status, *(e["kind"] for e in events if (e["chapter"], e["kind"]) not in known)])


def merge_setups(
    ours: Rows, theirs: Rows, since: Since, start: int, threads: set[int]
) -> Iterable[dict]:
    """The variant's setups, and those planted before `start` that only the original added or
    changed; `ours` holds nothing that was paid off later (`trim.trim_setups`)."""
    result = dict(theirs)
    for i, row in ours.items():
        if not row["planted_chapter"] or row["planted_chapter"] >= start:
            continue
        other = theirs.get(i)
        if since.added(row) if other is None else since.changed(row) and not since.changed(other):
            result[i] = row
    return [
        r | {"thread_id": r["thread_id"] if r["thread_id"] in threads else None}
        for r in result.values()
    ]
