"""app/table.py and app/jsonfile.py JsonDoc: the shared store helpers."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime

import pytest
from pydantic import BaseModel

from app.errors import AppError
from app.jsonfile import JsonDoc
from app.table import Table


class Tag(BaseModel):
    label: str


class Item(BaseModel):
    id: int
    shelf: int
    name: str
    tags: list[Tag] = []
    meta: dict | None = None
    done: bool = False
    created_at: datetime
    updated_at: datetime


@pytest.fixture
def items(tmp_path):
    path = tmp_path / "t.db"
    with sqlite3.connect(path) as conn:
        conn.execute(
            "CREATE TABLE items (id INTEGER PRIMARY KEY, shelf INTEGER, name TEXT, tags TEXT,"
            " meta TEXT, done INTEGER, created_at TEXT, updated_at TEXT)"
        )

    @contextmanager
    def connect(_key):
        conn = sqlite3.connect(path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    return Table(
        "items",
        Item,
        json_fields=("tags", "meta"),
        bool_fields=("done",),
        not_found_code="items.not_found",
        connect=connect,
    )


def test_insert_get_list(items):
    first = items.insert("db", {"shelf": 1, "name": "Ä", "tags": [Tag(label="x")], "done": True})
    assert first.id == 1 and first.tags == [Tag(label="x")] and first.done is True
    assert first.meta is None and first.created_at == first.updated_at
    items.insert("db", {"shelf": 2, "name": "B", "tags": [], "meta": {"k": "ü"}})
    assert items.get("db", 1) == first
    assert [i.name for i in items.list("db", "shelf = ?", (2,))] == ["B"]
    assert [i.name for i in items.list("db", order="name DESC")] == ["Ä", "B"]
    with items.open("db") as conn:
        raw = conn.execute("SELECT tags, meta, done FROM items WHERE id = 2").fetchone()
    assert raw["meta"] == '{"k": "ü"}' and raw["done"] is None


def test_get_with_match_and_404(items):
    items.insert("db", {"shelf": 1, "name": "A", "tags": []})
    assert items.find("db", 1, shelf=2) is None
    with pytest.raises(AppError) as exc:
        items.get("db", 1, shelf=2)
    assert exc.value.status_code == 404
    assert exc.value.detail == {"code": "items.not_found", "params": {"id": 1}}


def test_partial_update_and_delete(items):
    item = items.insert("db", {"shelf": 1, "name": "A", "tags": []})
    changed = items.update("db", item.id, {"name": "B", "done": True})
    assert (changed.name, changed.shelf, changed.done) == ("B", 1, True)
    assert changed.updated_at >= item.updated_at and changed.created_at == item.created_at
    with pytest.raises(AppError):
        items.update("db", 9, {"name": "C"})
    with items.open("db") as conn:  # several calls in one transaction
        items.delete(conn, item.id)
        assert items.find(conn, item.id) is None
    with pytest.raises(AppError):
        items.delete("db", item.id)


def test_table_without_code_raises_lookup_error(items):
    items.not_found_code = None
    with pytest.raises(LookupError):
        items.get("db", 1)


def test_json_doc(tmp_path):
    doc = JsonDoc(lambda name: tmp_path / f"{name}.json", Tag, lambda: Tag(label="new"))
    assert doc.load("a") == Tag(label="new")
    doc.save("a", Tag(label="saved"))
    assert doc.load("a") == Tag(label="saved")
    (tmp_path / "b.json").write_text("{broken", "utf-8")
    assert doc.load("b") == Tag(label="new")
    strict = JsonDoc(lambda name: tmp_path / f"{name}.json", Tag, lenient=False)
    with pytest.raises(ValueError):
        strict.load("b")
