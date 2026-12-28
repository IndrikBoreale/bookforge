"""A book that cannot be read (M33) is missing only from the list the pages show. Whatever makes,
replaces, removes or renumbers something still finds it: it fails and changes nothing, or keeps
it."""

import io
import sqlite3

import pytest

from app.projects import store as projects
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers.usage_rows import call
from tests.helpers.variants import series_dump

saga = backup_helpers.saga
DAMAGED = "title: ["


def damage(slug: str, part: str = projects.PROJECT_FILE) -> None:
    (projects.project_dir(slug) / part).write_text(DAMAGED * 50, "utf-8")


def everything() -> tuple:
    """All folders of books and their project.yaml, all series with their Bibles."""
    root, series = projects.projects_root(), series_store.series_root()
    return (
        {p.name: (p / projects.PROJECT_FILE).read_bytes() for p in root.iterdir()},
        {p.name: (p / "series.yaml").read_bytes() for p in series.iterdir()},
        {p.name: series_dump(p.name) for p in series.iterdir()},
    )


def refused(client, method: str, url: str, **data) -> bool:
    """The test client raises what the server answers with 500."""
    try:
        return client.request(method, url, **data).status_code >= 400
    except (*projects.UNREADABLE, sqlite3.DatabaseError):
        return True


def test_a_new_book_never_takes_its_folder(client, project):
    slug, new = project["slug"], {"title": project["title"], "genre": "fantasy"}
    damage(slug)
    before = everything()
    assert client.post("/api/projects", json=new).json()["detail"]["code"] == "project.slug_taken"
    assert refused(client, "POST", "/api/projects", json={**new, "title": "X", "slug": slug})
    assert projects.slug_used(slug) and projects.next_slug(slug) == f"{slug}-2"
    assert everything() == before


def test_an_import_never_replaces_it_unasked(client, project):
    slug = project["slug"]
    archive = client.post(f"/api/projects/{slug}/backup/export").content
    damage(slug)
    before = everything()
    for data in ({"slug": slug}, {"slug": slug, "replace": "false"}):
        files = {"file": ("b.zip", io.BytesIO(archive), "application/zip")}
        assert refused(client, "POST", "/api/backup/import", files=files, data=data)
    assert everything() == before


def test_its_translation_is_not_made_twice(client, project):
    slug = project["slug"]
    translation = client.post(f"/api/projects/{slug}/translations").json()["slug"]
    damage(translation)
    before = everything()
    assert refused(client, "POST", f"/api/projects/{slug}/translations")
    assert everything() == before


@pytest.mark.parametrize("part", [projects.PROJECT_FILE, "project.db"])
@pytest.mark.parametrize("damaged", [0, 1])
@pytest.mark.parametrize("change", ["order", "remove other", "remove", "next", "delete"])
def test_a_series_keeps_it_with_its_number(client, saga, change, damaged, part):
    series, *volumes = saga
    url = f"/api/series/{series}"
    damage(volumes[damaged], part)
    before = everything()
    calls = {
        "order": ("PATCH", url, {"json": {"volumes": volumes[::-1]}}),
        "remove other": ("DELETE", f"{url}/volumes/{volumes[1 - damaged]}", {}),
        "remove": ("DELETE", f"{url}/volumes/{volumes[damaged]}", {}),
        "next": ("POST", f"{url}/volumes/next", {"json": {"title": "Band drei"}}),
        "delete": ("DELETE", url, {}),
    }
    method, path, data = calls[change]
    failed = refused(client, method, path, **data)
    # Without its project.yaml only a volume after it can be added; its database is not needed for
    # the list of the volumes either
    own = change in ("remove", "delete")
    from_yaml = part == projects.PROJECT_FILE and (change != "next" or damaged == 1)
    assert failed == (own or from_yaml)
    if failed:
        assert everything() == before
    else:
        assert volumes[damaged] in series_store.get_series(series).volumes
        found = client.get(url).json()
        number = series_store.get_series(series).volumes.index(volumes[damaged]) + 1
        missing = {"number": number, "slug": volumes[damaged], "files_here": True}
        assert missing in found["missing_volumes"]


def test_the_costs_of_a_series_keep_a_damaged_volume(client, saga):
    series, first, second = saga
    call(first, 1.0)
    call(second, 2.0)
    before = client.get(f"/api/series/{series}/costs").json()
    damage(second)
    assert client.get(f"/api/series/{series}/costs").json() == before
    assert [v["slug"] for v in before["volumes"]] == [first, second]


def test_the_costs_of_a_series_are_never_too_low(client, saga):
    """A translation that cannot be read may belong to a volume: no sum instead of a wrong one."""
    series, first, _ = saga
    translation = client.post(f"/api/projects/{first}/translations").json()["slug"]
    call(translation, 5.0)
    assert client.get(f"/api/series/{series}/costs").json()["cost_usd"] > 0
    damage(translation)
    assert refused(client, "GET", f"/api/series/{series}/costs")
