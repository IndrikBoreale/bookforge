"""A project whose folder goes away while it is read (#476): an import replaces it, a plot variant
is adopted or discarded. It is missing then, not an error; an unreadable one stays an error."""

import shutil

import pytest

from app.projects import store as projects
from tests.helpers.files import lock_reads, on_read


@pytest.fixture
def slugs(client) -> list[str]:
    titles = ("Anfang", "Mitte", "Schluss")
    return [
        client.post("/api/projects", json={"title": t, "genre": "fantasy"}).json()["slug"]
        for t in titles
    ]


@pytest.mark.parametrize("gone", range(3))
def test_the_list_leaves_out_a_project_that_goes_meanwhile(client, slugs, gone, monkeypatch):
    """Whichever is read first: the others are still listed."""
    folder = projects.project_dir(slugs[gone])
    on_read(monkeypatch, "project.yaml", before=lambda: shutil.rmtree(folder))
    response = client.get("/api/projects")
    assert response.status_code == 200, response.text
    assert {p["slug"] for p in response.json()} == {*slugs} - {slugs[gone]}


def test_a_single_project_that_goes_meanwhile_is_not_found(client, slugs, monkeypatch):
    folder = projects.project_dir(slugs[0])
    on_read(monkeypatch, "project.yaml", before=lambda: shutil.rmtree(folder))
    response = client.get(f"/api/projects/{slugs[0]}")
    assert response.status_code == 404
    assert response.json()["detail"] == {"code": "project.not_found", "params": {"slug": slugs[0]}}


def test_a_stored_project_that_goes_meanwhile_is_none(client, slugs, monkeypatch):
    folder = projects.project_dir(slugs[0])
    on_read(monkeypatch, "project.yaml", before=lambda: shutil.rmtree(folder))
    assert projects.stored(slugs[0]) is None


def test_a_project_that_cannot_be_read_is_never_left_out(client, slugs, monkeypatch):
    lock_reads(monkeypatch, "project.yaml", times=float("inf"))
    for read in (projects.list_projects, lambda: projects.stored(slugs[0])):
        with pytest.raises(PermissionError):
            read()
