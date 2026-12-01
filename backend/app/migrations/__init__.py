"""Numbered schema migrations for the SQLite databases, tracked in PRAGMA user_version.

Each database has a folder of migration files next to this module: `project_db/`
(project.db), `global_db/` (global.db) and `series_db/` (series.db). The file
`NNNN_<name>.py` is step NNNN and brings the schema to version NNNN; numbers start at
0001 and have no gaps. A file defines either `SQL` (a script) or `up(conn)` (a function
taking the connection). Never edit, rename or renumber a released file: add a new file
with the next free number instead. Two branches that picked the same number fail at
import time (`load_migrations`), so the later one renames its file to the next number.

Databases created before user_version was used have version 0. Their schema can be
anywhere between the first release and the current one, so the first steps of each
folder are idempotent (CREATE ... IF NOT EXISTS, add_column only adds missing columns).
"""

import importlib.util
import re
import sqlite3
from collections.abc import Callable, Sequence
from pathlib import Path

Migration = str | Callable[[sqlite3.Connection], None]

_FILE_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.py$")


class MigrationError(RuntimeError):
    """A migration folder is inconsistent (bad name, duplicate or missing number)."""


def _load_step(path: Path, folder: str) -> Migration:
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
    return sql if sql is not None else up


def load_migrations(folder: str, root: Path | None = None) -> list[Migration]:
    """Load the steps of one database from `<root>/<folder>/NNNN_<name>.py` in order.

    Raises MigrationError for a badly named file, a duplicate number or a gap, so a
    clash between two branches shows up as soon as the code is imported."""
    directory = (root or Path(__file__).parent) / folder
    numbered: dict[int, Path] = {}
    for path in sorted(directory.glob("*.py")):
        if path.name == "__init__.py":
            continue
        match = _FILE_NAME.match(path.name)
        if not match:
            raise MigrationError(f"{folder}/{path.name}: expected a name like 0001_name.py")
        number = int(match.group(1))
        if number in numbered:
            raise MigrationError(
                f"duplicate migration number {number:04d} in {folder}: "
                f"{numbered[number].name} and {path.name}; rename the newer one to the next "
                "free number"
            )
        numbered[number] = path
    expected = list(range(1, len(numbered) + 1))
    if sorted(numbered) != expected:
        missing = sorted(set(expected) - set(numbered))
        raise MigrationError(
            f"migration numbers in {folder} must run 1..{len(numbered)} without gaps; "
            f"missing {', '.join(f'{n:04d}' for n in missing)}"
        )
    return [_load_step(numbered[n], folder) for n in expected]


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


def _version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def migrate(conn: sqlite3.Connection, migrations: Sequence[Migration]) -> None:
    """Apply all pending steps in one transaction (safe with concurrent connections)."""
    if _version(conn) >= len(migrations):
        return
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = _version(conn)  # another connection may have migrated meanwhile
        for number in range(version + 1, len(migrations) + 1):
            step = migrations[number - 1]
            if callable(step):
                step(conn)
            else:
                for statement in _statements(step):
                    conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {number}")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
