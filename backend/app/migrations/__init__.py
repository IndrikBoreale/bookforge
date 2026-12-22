"""Schema migrations for the SQLite databases, tracked by name in `schema_migrations`.

Each database has a folder of migration files next to this module: `project_db/`
(project.db), `global_db/` (global.db) and `series_db/` (series.db). A file defines
either `SQL` (a script) or `up(conn)` (a function taking the connection). Never edit,
rename or delete a released file: add a new one instead.

File names:
- New files are named `YYYYMMDDHHMM_<name>.py` (UTC time of writing, e.g.
  `202612021530_scene_notes.py`). Two branches that add a migration at the same time
  pick different names, so they no longer clash. Only an identical timestamp in the
  same folder is an error (`load_migrations`): rename your file to another minute.
- Legacy files `NNNN_<name>.py` (0001, 0002, ...) are the steps from before name-based
  tracking. They keep their names, must run 1..N without gaps, and a duplicate number
  is still an error.

Order: all legacy files in number order, then all timestamped files in time order.
Every step runs once per database, in one transaction with the bookkeeping:

- `schema_migrations(name TEXT PRIMARY KEY, applied_at TEXT)` records each applied step
  by its file stem (e.g. `0003_timeline`, `202612021530_scene_notes`). A step runs if its
  name is not recorded, so a timestamped file merged later than one with a newer
  timestamp still runs on databases that already have the newer one.
- `PRAGMA user_version` keeps its old meaning: the highest legacy step applied.
  Databases from before this table have their legacy steps 1..user_version recorded
  as applied on first contact (and on every later contact, in case code from before
  the switch ran a legacy step meanwhile). Timestamped steps never change user_version,
  so older code that only knows user_version still sees a consistent value.

Databases created before user_version was used have version 0. Their schema can be
anywhere between the first release and the current one, so the first steps of each
folder are idempotent (CREATE ... IF NOT EXISTS, add_column only adds missing columns).
"""

import importlib.util
import re
import sqlite3
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

Migration = str | Callable[[sqlite3.Connection], None]

_LEGACY_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+$")
_TIMESTAMP_NAME = re.compile(r"^(\d{12})_[a-z0-9_]+$")
_TABLE = "schema_migrations"


class MigrationError(RuntimeError):
    """A migration folder is inconsistent (bad name, duplicate or missing number)."""


@dataclass(frozen=True)
class Step:
    """One migration file: its stem (the name recorded in schema_migrations) and body."""

    name: str
    run: Migration

    @property
    def legacy_number(self) -> int | None:
        match = _LEGACY_NAME.match(self.name)
        return int(match.group(1)) if match else None

    @property
    def sort_key(self) -> tuple[int, str]:
        number = self.legacy_number
        return (0, f"{number:04d}") if number is not None else (1, self.name)


def _load_step(path: Path, folder: str) -> Step:
    spec = importlib.util.spec_from_file_location(f"app.migrations.{folder}.{path.stem}", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    sql, up = getattr(module, "SQL", None), getattr(module, "up", None)
    if (sql is None) == (up is None):
        raise MigrationError(f"{folder}/{path.name} must define exactly one of SQL or up(conn)")
    if sql is not None and not isinstance(sql, str):
        raise MigrationError(f"{folder}/{path.name}: SQL must be a string")
    if up is not None and not callable(up):
        raise MigrationError(f"{folder}/{path.name}: up must be a function")
    return Step(path.stem, sql if sql is not None else up)


def load_migrations(folder: str, root: Path | None = None) -> list[Step]:
    """Load the steps of one database from `<root>/<folder>/` in run order.

    Raises MigrationError for a badly named file, a duplicate legacy number or
    timestamp, or a gap in the legacy numbers, so an inconsistent folder shows up as
    soon as the code is imported."""
    directory = (root or Path(__file__).parent) / folder
    legacy: dict[int, Path] = {}
    timestamped: dict[str, Path] = {}
    for path in sorted(directory.glob("*.py")):
        if path.name == "__init__.py":
            continue
        if match := _LEGACY_NAME.match(path.stem):
            number = int(match.group(1))
            if number in legacy:
                raise MigrationError(
                    f"duplicate migration number {number:04d} in {folder}: "
                    f"{legacy[number].name} and {path.name}; name new files "
                    "YYYYMMDDHHMM_<name>.py instead"
                )
            legacy[number] = path
        elif match := _TIMESTAMP_NAME.match(path.stem):
            stamp = match.group(1)
            try:
                datetime.strptime(stamp, "%Y%m%d%H%M")
            except ValueError:
                raise MigrationError(
                    f"{folder}/{path.name}: {stamp} is not a valid YYYYMMDDHHMM timestamp"
                ) from None
            if stamp in timestamped:
                raise MigrationError(
                    f"duplicate migration timestamp {stamp} in {folder}: "
                    f"{timestamped[stamp].name} and {path.name}; change the newer one's "
                    "timestamp"
                )
            timestamped[stamp] = path
        else:
            raise MigrationError(
                f"{folder}/{path.name}: expected a name like YYYYMMDDHHMM_name.py "
                "(or a legacy 0001_name.py)"
            )
    expected = list(range(1, len(legacy) + 1))
    if sorted(legacy) != expected:
        missing = sorted(set(expected) - set(legacy))
        raise MigrationError(
            f"legacy migration numbers in {folder} must run 1..{len(legacy)} without gaps; "
            f"missing {', '.join(f'{n:04d}' for n in missing)}"
        )
    paths = [legacy[n] for n in expected] + [timestamped[s] for s in sorted(timestamped)]
    return [_load_step(path, folder) for path in paths]


def columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def add_column(conn: sqlite3.Connection, table: str, column: str, decl: str = "TEXT") -> None:
    """ALTER TABLE ... ADD COLUMN, skipped if the column already exists."""
    if column not in columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def _statements(script: str) -> list[str]:
    """Split an SQL script into complete statements (trigger bodies stay intact)."""
    statements, current = [], ""
    for line in script.splitlines(keepends=True):
        current += line
        if sqlite3.complete_statement(current):
            statements.append(current.strip())
            current = ""
    if current.strip():
        statements.append(current.strip())
    return statements


# Rows a plot variant can add to one table before its numbers end (app/variants/ranges.py)
ID_RANGE = 100_000


def id_tables(conn: sqlite3.Connection) -> list[str]:
    """Tables with AUTOINCREMENT IDs."""
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND sql LIKE '%AUTOINCREMENT%'"
    )
    return [r[0] for r in rows]


def last_id(conn: sqlite3.Connection) -> int:
    """The highest counter of all AUTOINCREMENT tables."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'sqlite_sequence'").fetchone():
        return 0
    return conn.execute("SELECT coalesce(max(seq), 0) FROM sqlite_sequence").fetchone()[0]


def _keep_id_range(conn: sqlite3.Connection) -> None:
    """A table added after a plot variant was created starts in the variant's own ID range."""
    start = last_id(conn) // ID_RANGE * ID_RANGE
    if start:
        known = {r[0] for r in conn.execute("SELECT name FROM sqlite_sequence")}
        conn.executemany(
            "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)",
            [(table, start) for table in id_tables(conn) if table not in known],
        )


def _version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _has_table(conn: sqlite3.Connection) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (_TABLE,)
    ).fetchone()
    return row is not None


def applied_names(conn: sqlite3.Connection) -> set[str]:
    """Names recorded in schema_migrations (empty if the table does not exist yet)."""
    if not _has_table(conn):
        return set()
    return {r[0] for r in conn.execute(f"SELECT name FROM {_TABLE}")}


def _pending(conn: sqlite3.Connection, steps: Sequence[Step]) -> list[Step]:
    """Steps not applied yet: neither recorded nor a legacy step within user_version."""
    applied, version = applied_names(conn), _version(conn)
    return [
        step
        for step in sorted(steps, key=lambda s: s.sort_key)
        if step.name not in applied and (step.legacy_number is None or step.legacy_number > version)
    ]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _record_legacy(conn: sqlite3.Connection, steps: Sequence[Step]) -> None:
    """Record the legacy steps covered by user_version (applied by code before the switch)."""
    version = _version(conn)
    conn.executemany(
        f"INSERT OR IGNORE INTO {_TABLE} (name, applied_at) VALUES (?, ?)",
        [
            (step.name, _now())
            for step in steps
            if step.legacy_number is not None and step.legacy_number <= version
        ],
    )


def migrate(conn: sqlite3.Connection, steps: Sequence[Step]) -> None:
    """Apply all pending steps in one transaction (safe with concurrent connections)."""
    if {step.name for step in steps} <= applied_names(conn):
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {_TABLE} (name TEXT PRIMARY KEY, applied_at TEXT)"
        )
        _record_legacy(conn, steps)
        for step in _pending(conn, steps):  # re-read: another connection may have migrated
            if callable(step.run):
                step.run(conn)
            else:
                for statement in _statements(step.run):
                    conn.execute(statement)
            conn.execute(
                f"INSERT INTO {_TABLE} (name, applied_at) VALUES (?, ?)", (step.name, _now())
            )
            number = step.legacy_number
            if number is not None and number > _version(conn):
                conn.execute(f"PRAGMA user_version = {number}")
        _keep_id_range(conn)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
