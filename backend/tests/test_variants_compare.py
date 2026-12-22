"""Comparing a plot variant with its original (M31): pairing, differences, reading only."""

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate, ChapterUpdate
from app.outline import store as outline
from app.outline.models import OutlineEntryInput
from app.projects import store as projects
from app.projects.db import connect as project_connect
from tests.helpers.series import write_book


def plan(slug: str, *titles: str) -> None:
    entries = [OutlineEntryInput(title=t, goal=f"Ziel {t}", events="E") for t in titles]
    outline.save_outline(slug, entries)


def compare(client, slug):
    response = client.get(f"/api/projects/{slug}/variants/comparison")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture
def versions(client, project):
    """Four planned chapters, two of them written, and a variant from chapter 2 on."""
    slug = project["slug"]
    plan(slug, "A", "B", "C", "D")
    write_book(slug, ["Text eins.", "Text zwei hier."])
    chapters.create_chapter(slug, ChapterCreate(title="Drei", brief="Notiz 3"))
    made = client.post(
        f"/api/projects/{slug}/variants", json={"title": "Mara flieht", "branch_from": 2}
    )
    assert made.status_code == 201, made.text
    return slug, made.json()["slug"]


def test_a_new_variant_has_the_same_plan_and_no_texts(client, versions):
    original, variant = versions
    data = compare(client, variant)
    assert (data["original"], data["variant"]) == (original, variant)
    assert (data["variant_title"], data["branch_from"]) == ("Mara flieht", 2)
    # The shared chapter 1 is left out; chapter 4 is only planned in the outline
    assert [c["number"] for c in data["chapters"]] == [2, 3, 4]
    assert all(c["changed"] == [] for c in data["chapters"])
    second, _, fourth = data["chapters"]
    assert (second["original"]["status"], second["original"]["words"]) == ("approved", 3)
    assert (second["variant"]["status"], second["variant"]["words"]) == ("planned", 0)
    assert second["variant"]["goal"] == "Ziel B"
    assert fourth["original"]["status"] is None and fourth["original"]["title"] == "D"


def test_names_the_parts_of_the_plan_that_differ(client, versions):
    _, variant = versions
    plan(variant, "A", "B2", "C", "D")
    chapters.update_chapter(variant, 3, ChapterUpdate(title="Flucht", brief="Notiz 3\n"))
    second, third, fourth = compare(client, variant)["chapters"]
    assert second["changed"] == ["title", "goal"]
    assert third["changed"] == ["chapter_title"]  # a trailing line break is no difference
    assert fourth["changed"] == []


def test_marks_chapters_only_one_version_has(client, versions):
    original, variant = versions
    plan(variant, "A", "B")
    plan(original, "A", "B", "C", "D", "E")
    chapters.delete_chapter(variant, 3)
    data = compare(client, variant)["chapters"]
    assert [c["number"] for c in data] == [2, 3, 4, 5]
    assert [c["variant"] is None for c in data] == [False, True, True, True]
    assert all(c["original"] and c["changed"] == [] for c in data)

    plan(original, "A", "B")
    chapters.delete_chapter(original, 3)
    plan(variant, "A", "B", "C")
    assert compare(client, variant)["chapters"][-1]["original"] is None


def test_only_reads(client, versions):
    def state():
        for slug in versions:
            with project_connect(slug) as conn:
                yield list(conn.iterdump())
            root = projects.project_dir(slug)
            yield {p: p.stat().st_mtime_ns for p in root.rglob("*") if p.suffix != ".db"}

    before = list(state())
    compare(client, versions[1])
    assert list(state()) == before


def test_needs_a_variant_and_its_original(client, versions, monkeypatch):
    original, variant = versions
    response = client.get(f"/api/projects/{original}/variants/comparison")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "variants.no_variant"

    stored = projects.stored
    monkeypatch.setattr(projects, "stored", lambda s: None if s == original else stored(s))
    response = client.get(f"/api/projects/{variant}/variants/comparison")
    assert response.status_code == 404
    assert response.json()["detail"] == {
        "code": "variants.original_missing",
        "params": {"slug": original},
    }
