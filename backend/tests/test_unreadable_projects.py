"""A book that cannot be read (M33): it hides only itself on the pages that show all books, and the
system status names it. What changes other books must not take it for missing."""

import pytest

from app.jobs import sources
from app.projects import store as projects
from app.series import store as series_store
from tests.helpers import backup as backup_helpers

saga = backup_helpers.saga


def damage(slug: str) -> None:
    (projects.project_dir(slug) / projects.PROJECT_FILE).write_text("title: [", "utf-8")


def slugs(client) -> set[str]:
    return {p["slug"] for p in client.get("/api/projects").json()}


@pytest.mark.parametrize("text", ["title: [", "", "title: 3\n", "\x00"])
def test_a_damaged_book_hides_only_itself(client, project, text):
    slug = project["slug"]
    other = client.post("/api/projects", json={"title": "Zweites", "genre": "fantasy"}).json()
    assert client.get("/api/health").json()["unreadable_projects"] == []
    (projects.project_dir(slug) / projects.PROJECT_FILE).write_text(text, "utf-8")

    assert slugs(client) == {other["slug"]}
    assert client.get("/api/health").json()["unreadable_projects"] == [slug]
    assert client.get("/api/activity").status_code == 200
    assert sources.collect() == []
    with pytest.raises(projects.UNREADABLE):
        projects.list_projects()


def test_a_folder_without_a_project_is_no_damaged_book(client, project):
    slug = project["slug"]
    (projects.projects_root() / "leer").mkdir()
    (projects.projects_root() / "datei.txt").write_text("x", "utf-8")
    assert slugs(client) == {slug}
    assert client.get("/api/health").json()["unreadable_projects"] == []


@pytest.mark.parametrize("part", ["project", "database"])
def test_a_series_shows_its_other_volumes(client, saga, part):
    series, first, second = saga
    if part == "project":
        damage(second)
    else:
        (projects.project_dir(second) / "project.db").write_bytes(b"no database" * 100)

    found = client.get(f"/api/series/{series}").json()
    assert [v["slug"] for v in found["volume_info"]] == [first]
    # On this computer: the page does not offer to remove it as if it were gone
    assert found["missing_volumes"] == [{"number": 2, "slug": second, "files_here": True}]
    assert client.get(f"/api/series/{series}/costs").status_code == 200
    assert series_store.get_series(series).volumes == [first, second]


def test_another_damaged_series_is_no_fault_of_the_volumes(client, saga):
    series, first, second = saga
    other = series_store.series_root() / "andere"
    other.mkdir()
    (other / "series.yaml").write_text("title: [", "utf-8")
    found = client.get(f"/api/series/{series}").json()
    assert [v["slug"] for v in found["volume_info"]] == [first, second]
    assert found["missing_volumes"] == []
