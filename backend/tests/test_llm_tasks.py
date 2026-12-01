"""Shared helpers for Claude background tasks."""

import logging

from pydantic import BaseModel

from app.errors import AppError
from app.llm.tasks import run_safely, valid_items


class Item(BaseModel):
    name: str
    count: int


def test_valid_items_skips_invalid_entries():
    raw = [{"name": "a", "count": 1}, {"name": "b"}, "junk", {"name": "c", "count": "2"}]
    assert valid_items(raw, Item) == [Item(name="a", count=1), Item(name="c", count=2)]


def test_run_safely_runs_task():
    calls = []
    run_safely(lambda: calls.append("ran"), "never logged")
    assert calls == ["ran"]


def test_run_safely_logs_and_reports_error_code(caplog):
    codes = []

    def fail():
        raise AppError(502, "llm.invalid_json")

    with caplog.at_level(logging.ERROR):
        run_safely(fail, "Task for chapter 3 failed", on_error=codes.append)
    assert codes == ["llm.invalid_json"]
    assert "Task for chapter 3 failed" in caplog.text


def test_run_safely_reports_unknown_for_other_errors():
    codes = []
    run_safely(lambda: 1 / 0, "boom", on_error=codes.append)
    assert codes == ["unknown"]
