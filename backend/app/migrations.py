"""Numbered schema migrations for the SQLite databases, tracked in PRAGMA user_version.

Each database has a list of steps; step N (1-based) brings the schema to version N. A
step is either an SQL script or a function taking the connection. Never edit or reorder
existing steps once released: append a new step instead.

Databases created before this module existed have user_version 0. Their schema can be
anywhere between the first release and the current one, so the first steps of each list
are idempotent (CREATE ... IF NOT EXISTS, add_column only adds missing columns).
"""

import sqlite3
from collections.abc import Callable, Sequence

Migration = str | Callable[[sqlite3.Connection], None]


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
