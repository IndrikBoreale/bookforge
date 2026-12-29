"""Costs of a series (M33): what counts, and the volume recap on the budget of its volume."""

import shutil

import pytest

from app.chapters import store as chapters
from app.costs import tracker
from app.db import connect
from app.llm import client as llm
from app.migrations import load_migrations
from app.projects import store as projects
from app.projects.models import ProjectCreate
from app.series import recap
from tests.helpers import backup as backup_helpers
from tests.helpers.llm import FakeLLM
from tests.helpers.series_delete import take_away
from tests.helpers.variants import make_variant

MODEL = "claude-opus-4-8"
saga = backup_helpers.saga


def spend(slug: str | None, calls: int = 1) -> float:
    ctx = tracker.UsageContext(project=slug, action="draft")
    usage = {"input_tokens": 1000, "output_tokens": 1000}
    return sum(tracker.record(MODEL, usage, ctx=ctx) for _ in range(calls))


def costs(client, series: str) -> tuple[float, dict]:
    response = client.get(f"/api/series/{series}/costs")
    assert response.status_code == 200, response.text
    body = response.json()
    return body["cost_usd"], {v["slug"]: v for v in body["volumes"]}


def billed() -> None:
    """Claude answers with a recap and reports what it cost."""

    def answer(_call: dict) -> str:
        llm.report_usage(MODEL, {"input_tokens": 1000, "output_tokens": 100})
        return "Mara hat das Licht gefunden."

    FakeLLM({"Stand am Ende des Bandes": answer}, strict=True).install()


def approved(client, slug: str) -> None:
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Eins"})
    chapters.mark_approved(slug, 1, "Mara findet das Licht.")


def test_a_series_counts_volumes_variants_and_translations(client, saga):
    series, first, second = saga
    data = {"title": "Saga EN", "genre": "fantasy", "slug": "saga-en"}
    assert client.post("/api/projects", json=data).status_code == 201
    projects.set_translation_of("saga-en", first)
    other = client.post("/api/projects", json={**data, "slug": "anderes"}).json()["slug"]
    one = spend(first)
    spend(second, 2)
    spend("saga-en", 3)
    spend(other)
    spend(None)

    total, volumes = costs(client, series)
    assert total == pytest.approx(6 * one)
    assert list(volumes) == [first, second]
    assert volumes[first]["cost_usd"] == pytest.approx(4 * one)
    assert volumes[first]["translations_usd"] == pytest.approx(3 * one)
    assert volumes[second]["cost_usd"] == pytest.approx(2 * one)
    assert volumes[second]["translations_usd"] == 0


def translation(source: str, slug: str = "saga-en") -> str:
    projects.create_project(ProjectCreate(slug=slug, title="Saga EN", genre="fantasy"))
    return projects.set_translation_of(slug, source).slug


def test_a_translation_that_is_no_longer_here_still_counts(client, saga):
    series, first, _second = saga
    one = spend(first)
    spend(translation(first), 3)
    shutil.rmtree(projects.projects_root() / "saga-en")

    total, volumes = costs(client, series)
    assert total == volumes[first]["cost_usd"] == pytest.approx(4 * one)
    assert volumes[first]["translations_usd"] == pytest.approx(3 * one)


def test_a_new_book_under_the_name_of_a_deleted_translation_counts_apart(client, saga):
    series, first, _second = saga
    one = spend(translation(first))
    shutil.rmtree(projects.projects_root() / "saga-en")
    projects.create_project(ProjectCreate(slug="saga-en", title="Neu", genre="fantasy"))
    spend("saga-en", 5)
    assert costs(client, series)[0] == pytest.approx(one)


def test_calls_without_a_recorded_original_count_as_long_as_the_translation_is_here(client, saga):
    """Its project.yaml could not be read when the column was filled; nothing counts twice."""
    series, first, _second = saga
    one = spend(translation(first), 2) / 2
    with connect() as conn:
        conn.execute("UPDATE llm_usage SET original = NULL WHERE id = 1")
    assert costs(client, series)[0] == pytest.approx(2 * one)


def test_a_recorded_translation_that_became_a_volume_counts_once(client, saga):
    series, first, second = saga
    one = spend(first)
    spent = spend(second, 2)
    with connect() as conn:  # As if `second` had been a translation of `first` before
        conn.execute("UPDATE llm_usage SET original = ? WHERE project = ?", (first, second))
    total, volumes = costs(client, series)
    assert total == pytest.approx(one + spent)
    assert volumes[second]["cost_usd"] == pytest.approx(spent)


def test_the_migration_fills_the_translations_that_are_here(client, saga):
    _series, first, _second = saga
    spend(first)
    spend(translation(first))
    spend(translation(first, "gone-en"))
    spend(translation(first, "broken-en"))
    shutil.rmtree(projects.projects_root() / "gone-en")
    (projects.projects_root() / "broken-en" / projects.PROJECT_FILE).write_text(": {", "utf-8")
    (projects.projects_root() / "leer").mkdir()
    [step] = [s for s in load_migrations("global_db") if s.name.endswith("_usage_original")]
    with connect() as conn:
        conn.execute("UPDATE llm_usage SET original = NULL")
        for _ in range(2):  # Also a second time
            step.run(conn)
        rows = conn.execute("SELECT project, original FROM llm_usage").fetchall()
    assert {r["project"]: r["original"] for r in rows} == {
        first: None,
        "saga-en": first,
        "gone-en": None,
        "broken-en": None,
    }


def test_a_plot_variant_counts_towards_its_volume(client, saga):
    series, first, _second = saga
    one = spend(first)
    spend(make_variant(first).slug)
    total, volumes = costs(client, series)
    assert total == volumes[first]["cost_usd"] == pytest.approx(2 * one)


def test_a_volume_that_is_not_here_counts_with_what_was_recorded(client, saga):
    series, first, second = saga
    one = spend(first)
    spend(second, 2)
    take_away(second)
    total, volumes = costs(client, series)
    assert total == pytest.approx(3 * one)
    assert volumes[second]["cost_usd"] == pytest.approx(2 * one)


def test_a_book_removed_from_the_series_no_longer_counts(client, saga):
    series, first, second = saga
    one = spend(first)
    spend(second, 2)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    total, volumes = costs(client, series)
    assert total == pytest.approx(one) and list(volumes) == [first]


def test_unknown_series_and_series_without_calls(client, saga):
    assert client.get("/api/series/gibt-es-nicht/costs").status_code == 404
    assert costs(client, saga[0])[0] == 0


def test_the_recap_is_booked_to_its_volume_and_its_budget(client, saga):
    billed()
    series, first, second = saga
    approved(client, first)
    path = f"/api/series/{series}/volumes/{first}/summary"
    assert client.post(path).status_code == 200

    usage = client.get(f"/api/projects/{first}/costs").json()
    assert [(r["key"], r["calls"]) for r in usage["by_action"]] == [("series_recap", 1)]
    assert usage["chapters"] == [] and usage["budget"]["spent_usd"] > 0
    assert tracker.project_usage(second).total.calls == 0

    client.put(f"/api/projects/{first}/costs/budget", json={"limit_usd": 0})
    blocked = client.post(path)
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["code"] == "costs.budget_exceeded"
    confirmed = client.post(path, headers={"X-BookForge-Budget-Confirmed": "1"})
    assert confirmed.status_code == 200
    assert tracker.project_usage(first).total.calls == 2


def test_the_next_volume_starts_although_the_budget_of_the_last_one_is_used_up(client, saga):
    """Its recap is optional: it is left out instead of stopping the new volume halfway."""
    billed()
    series, _first, second = saga
    approved(client, second)
    client.put(f"/api/projects/{second}/costs/budget", json={"limit_usd": 0})
    path = f"/api/series/{series}/volumes/next"
    assert client.post(path, json={"title": "Band drei"}).status_code == 201
    assert recap.get_summary(series, second).summary == ""

    client.put(f"/api/projects/{second}/costs/budget", json={"limit_usd": None})
    third = client.get(f"/api/series/{series}").json()["volumes"][-1]
    approved(client, third)
    created = client.post(path, json={"title": "Band vier"}).json()["slug"]
    # Booked to the volume it is about, not to the new one
    assert tracker.project_usage(third).total.calls == 1
    assert tracker.project_usage(created).total.calls == 0


def test_the_job_list_tells_when_a_call_was_recorded(client, project):
    before = client.get("/api/jobs").json()["last_call"]
    spend(project["slug"])
    assert client.get("/api/jobs").json()["last_call"] > before
