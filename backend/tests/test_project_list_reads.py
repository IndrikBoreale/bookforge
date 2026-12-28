"""The list of all projects is read with every page and by the job list: the series files are read
once for all of them, not once per project (80 projects and 20 series took ten times as long)."""

import pytest

from app import jsonfile
from app.projects import store as projects
from app.series import store as series_store


@pytest.fixture
def shelf(client) -> list[str]:
    """Four books; the first two are volumes of a series of their own."""
    slugs = [f"buch-{n}" for n in range(1, 5)]
    for slug in slugs:
        data = {"title": slug, "genre": "fantasy", "slug": slug}
        assert client.post("/api/projects", json=data).status_code == 201
    for slug in slugs[:2]:
        data = {"title": f"Reihe {slug}", "from_project": slug}
        assert client.post("/api/series", json=data).status_code == 201
    return slugs


@pytest.fixture
def series_reads(monkeypatch) -> list[str]:
    """The series files read since the test began."""
    reads, read_text = [], jsonfile.read_text

    def counted(path):
        if path.name == series_store.SERIES_FILE:
            reads.append(path.parent.name)
        return read_text(path)

    monkeypatch.setattr(jsonfile, "read_text", counted)
    return reads


def test_each_series_is_read_once_for_all_projects(shelf, series_reads):
    found = {p.slug: p for p in projects.list_projects()}
    assert sorted(series_reads) == ["reihe-buch-1", "reihe-buch-2"]
    assert {slug: found[slug].series for slug in shelf} == {
        "buch-1": "reihe-buch-1",
        "buch-2": "reihe-buch-2",
        "buch-3": None,
        "buch-4": None,
    }
    assert found["buch-1"].volume == 1


def test_the_list_shows_every_project_as_it_opens(client, shelf):
    client.patch("/api/projects/buch-1", json={"naming_rules": ["Nordische Namen"]})
    listed = {p.slug: p for p in projects.list_projects()}
    assert listed == {slug: projects.get_project(slug) for slug in shelf}


def test_without_plot_variants_no_series_is_read(shelf, series_reads):
    assert projects.variants_of("buch-3") == []
    assert series_reads == []
