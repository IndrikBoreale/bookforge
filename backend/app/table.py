"""One SQLite table as Pydantic models: get-or-404, list, insert, partial update, delete.

    threads = Table("plot_threads", PlotThread, json_fields=("events",),
                    bool_fields=("proposed",), not_found_code="outline.thread_not_found")
    threads.get(slug, 3)                      # PlotThread, or 404 outline.thread_not_found
    threads.list(slug, "status = ?", ("open",), order="id")
    threads.insert(slug, {"title": "Erbe", "events": [...]})   # the new row as PlotThread
    threads.update(slug, 3, {"status": "resolved"})            # only these columns
    threads.delete(slug, 3)

The first argument is the database key passed to `connect` (the project slug for the
default `app/projects/db.py`) or an open connection, so several calls can share one
transaction. JSON fields are written with `json.dumps(ensure_ascii=False)` (models inside are
dumped) and read back with `row_to_dict`; bool fields are stored as 0/1. `created_at` and
`updated_at` are set from `now_iso()` when the model has them. Joins and bulk statements
stay raw SQL.
"""

import json
import sqlite3
from collections.abc import Callable, Iterable, Mapping
from contextlib import AbstractContextManager, nullcontext
from typing import Any

from pydantic import BaseModel

from app.clock import now_iso
from app.db import row_to_dict
from app.errors import not_found
from app.projects import db as project_db

Target = str | sqlite3.Connection


def _dump(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    raise TypeError(f"{type(value).__name__} is not JSON serializable")


class Table[M: BaseModel]:
    def __init__(
        self,
        name: str,
        model: type[M],
        *,
        json_fields: Iterable[str] = (),
        bool_fields: Iterable[str] = (),
        not_found_code: str | None = None,
        connect: Callable[[str], AbstractContextManager[sqlite3.Connection]] = project_db.connect,
        key: str = "id",
    ) -> None:
        self.name, self.model, self.key = name, model, key
        self.json_fields, self.bool_fields = tuple(json_fields), tuple(bool_fields)
        self.not_found_code = not_found_code
        self.connect = connect

    def open(self, target: Target) -> AbstractContextManager[sqlite3.Connection]:
        if isinstance(target, sqlite3.Connection):
            return nullcontext(target)
        return self.connect(target)

    def row(self, row: sqlite3.Row) -> M:
        data = row_to_dict(row, json_fields=self.json_fields, bool_fields=self.bool_fields)
        return self.model.model_validate(data)

    def encode(self, values: Mapping[str, Any]) -> dict[str, Any]:
        """Column values as stored: JSON text and 0/1 flags."""
        out = dict(values)
        for name in self.json_fields:
            if out.get(name) is not None:
                out[name] = json.dumps(out[name], ensure_ascii=False, default=_dump)
        for name in self.bool_fields:
            if name in out and out[name] is not None:
                out[name] = int(out[name])
        return out

    def _match(self, key: Any, match: Mapping[str, Any]) -> tuple[str, tuple]:
        columns = {self.key: key, **match}
        return " AND ".join(f"{c} = ?" for c in columns), tuple(columns.values())

    def find(self, target: Target, key: Any, **match: Any) -> M | None:
        """The row with this key (and the `match` column values), or None."""
        where, params = self._match(key, match)
        with self.open(target) as conn:
            row = conn.execute(f"SELECT * FROM {self.name} WHERE {where}", params).fetchone()
        return self.row(row) if row else None

    def get(self, target: Target, key: Any, **match: Any) -> M:
        """Like `find`, but a missing row raises `not_found(not_found_code, id=key)`."""
        found = self.find(target, key, **match)
        if found is None:
            raise self._missing(key)
        return found

    def _missing(self, key: Any) -> Exception:
        if self.not_found_code is None:
            return LookupError(f"{self.name}: no row {key!r} (no not_found_code set)")
        return not_found(self.not_found_code, id=key)

    def list(
        self, target: Target, where: str = "", params: Iterable = (), *, order: str | None = None
    ) -> list[M]:
        sql = f"SELECT * FROM {self.name}"
        if where:
            sql += f" WHERE {where}"
        sql += f" ORDER BY {order or self.key}"
        with self.open(target) as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [self.row(r) for r in rows]

    def _stamped(self, values: Mapping[str, Any], *stamps: str) -> dict[str, Any]:
        now = now_iso()
        extra = {s: now for s in stamps if s in self.model.model_fields and s not in values}
        return self.encode({**values, **extra})

    def insert(self, target: Target, values: Mapping[str, Any]) -> M:
        """Inserts a row and returns it as the model."""
        data = self._stamped(values, "created_at", "updated_at")
        columns = ", ".join(data)
        marks = ", ".join("?" * len(data))
        with self.open(target) as conn:
            cur = conn.execute(
                f"INSERT INTO {self.name} ({columns}) VALUES ({marks})", tuple(data.values())
            )
            key = data.get(self.key, cur.lastrowid)
            return self.get(conn, key)

    def update(self, target: Target, key: Any, changes: Mapping[str, Any], **match: Any) -> M:
        """Sets only the given columns (plus `updated_at`); 404 if the row does not exist."""
        data = self._stamped(changes, "updated_at")
        where, params = self._match(key, match)
        with self.open(target) as conn:
            if data:
                sets = ", ".join(f"{c} = ?" for c in data)
                conn.execute(
                    f"UPDATE {self.name} SET {sets} WHERE {where}", (*data.values(), *params)
                )
            return self.get(conn, key, **match)

    def delete(self, target: Target, key: Any, **match: Any) -> None:
        """Deletes the row; 404 if it does not exist."""
        where, params = self._match(key, match)
        with self.open(target) as conn:
            cur = conn.execute(f"DELETE FROM {self.name} WHERE {where}", params)
        if cur.rowcount == 0:
            raise self._missing(key)
