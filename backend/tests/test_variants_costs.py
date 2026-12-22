"""Costs of plot variants (M31) count towards the original's budget."""

import importlib
import shutil
import sqlite3
from pathlib import Path

import pytest

from app.costs import tracker
from app.errors import AppError
from app.migrations import global_db
from app.projects import store as projects
from tests.helpers.variants import make_variant

MODEL = "claude-opus-4-8"


def spend(slug: str | None, chapter: int = 1) -> float:
    ctx = tracker.UsageContext(project=slug, chapter=chapter, action="draft")
    return tracker.record(MODEL, {"input_tokens": 1000, "output_tokens": 1000}, ctx=ctx)


@pytest.fixture
def pair(project):
    return project["slug"], make_variant(project["slug"]).slug


def test_totals_and_budget_sum_by_book(client, pair):
    original, variant = pair
    cost = spend(original)
    spend(variant, 2)
    spend(None)
    client.put(f"/api/projects/{original}/costs/budget", json={"limit_usd": cost * 1.5})

    usage = client.get(f"/api/projects/{original}/costs").json()
    assert usage["total"]["cost_usd"] == pytest.approx(2 * cost)
    assert [(r["key"], r["calls"]) for r in usage["by_action"]] == [("draft", 2)]
    assert [c["chapter"] for c in usage["chapters"]] == [1]
    assert [(r["key"], r["calls"]) for r in usage["variants"]] == [(variant, 1)]
    assert usage["budget"]["state"] == "exceeded"

    own = client.get(f"/api/projects/{variant}/costs").json()
    assert own["total"]["cost_usd"] == pytest.approx(cost)
    assert [c["chapter"] for c in own["chapters"]] == [2] and own["variants"] == []
    assert own["budget"] == usage["budget"] == tracker.get_budget(variant).model_dump()

    overall = client.get("/api/costs").json()
    assert {r["key"]: r["calls"] for r in overall["by_project"]} == {original: 2, "": 1}


def test_variant_is_blocked_by_the_shared_budget(pair):
    original, variant = pair
    cost = spend(original)
    tracker.set_budget(original, cost)
    with pytest.raises(AppError) as error:
        tracker.check_budget(tracker.UsageContext(project=variant))
    assert error.value.detail["code"] == "costs.budget_exceeded"
    # One limit for both, wherever it is set
    tracker.set_budget(variant, cost * 10)
    assert tracker.get_budget(original).limit_usd == pytest.approx(cost * 10)
    tracker.check_budget(tracker.UsageContext(project=variant))
    tracker.set_budget(variant, None)
    assert tracker.get_budget(original).state == "none"


def test_discarded_variant_still_counts(pair):
    original, variant = pair
    cost = spend(variant)
    shutil.rmtree(projects.project_dir(variant))
    usage = tracker.project_usage(original)
    assert usage.budget.spent_usd == usage.total.cost_usd == pytest.approx(cost)
    assert [r.key for r in usage.variants] == [variant] and usage.chapters == []


def test_cache_estimates_stay_by_project(pair):
    original, variant = pair
    spend(variant)
    assert tracker.last_call_at(original) is None
    assert tracker.last_call_at(variant) is not None
    since = "2000-01-01"
    assert tracker.usage_since(original, 1, since).calls == 0
    assert tracker.usage_since(variant, 1, since).calls == 1
    assert tracker.spent_since(original, 1, since, "draft") == 0
    assert tracker.spent_since(variant, 1, since, "draft") > 0


def test_migration_backfills_the_book():
    conn = sqlite3.connect(":memory:")
    conn.executescript(_step("0006_costs").SQL)
    insert = "INSERT INTO llm_usage (project, action, model, created_at) VALUES (?, 'x', 'm', 't')"
    conn.executemany(insert, [("buch",), (None,)])
    [name] = [p.stem for p in Path(global_db.__path__[0]).glob("*_usage_book.py")]
    _step(name).up(conn)
    rows = conn.execute("SELECT project, book FROM llm_usage").fetchall()
    assert rows == [("buch", "buch"), (None, None)]
    conn.close()


def _step(name: str):
    return importlib.import_module(f"{global_db.__name__}.{name}")
