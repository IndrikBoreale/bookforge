"""Backups of a plot variant (M31), and of a book that has variants."""

import io
import shutil
import zipfile

import pytest

from app.backup import auto
from app.projects import store as projects
from tests.helpers.backup import _export, _upload
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, rows


@pytest.fixture
def pair(client, project):
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    data = {"title": "Mara flieht", "branch_from": 2}
    return slug, client.post(f"/api/projects/{slug}/variants", json=data).json()["slug"]


def restore(client, data, **form):
    return _upload(client, "/api/backup/import", data, **form)


def new_id(slug: str) -> int:
    return add_rows(slug, "plot_threads", {"title": "Neu"})[0]


def test_round_trip_of_a_variant(client, pair):
    original, variant = pair
    before = projects.get_project(variant)
    kept = new_id(variant)
    data = _export(client, variant)
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        assert "project/variant.json" in zf.namelist()
        assert not any(n.startswith("series/") for n in zf.namelist())
    lost = new_id(variant)
    response = restore(client, data, slug=variant, replace=True)
    assert response.status_code == 201 and response.json()["warnings"] == []
    after = projects.get_project(variant)
    assert (after.variant_of, after.branch_from, after.branched_at) == (
        original,
        2,
        before.branched_at,
    )
    assert rows(variant, "SELECT id FROM plot_threads") == [(kept,)]
    # Numbers given out after the backup are never given out again
    assert new_id(variant) > lost


def test_a_copy_is_a_second_variant_with_ids_of_its_own(client, pair):
    original, variant = pair
    new_id(variant)
    name = auto.create_backup(variant).name
    path = f"/api/projects/{variant}/backups/{name}/restore"
    copy = client.post(path, json={"mode": "copy"}).json()["project"]
    assert copy["variant_of"] == original and copy["slug"] not in pair
    assert {v.slug for v in projects.variants_of(original)} == {variant, copy["slug"]}
    assert len({new_id(slug) for slug in (original, variant, copy["slug"])}) == 3


@pytest.mark.parametrize("gone", [False, True])
def test_never_replaces_its_original(client, pair, gone):
    original, variant = pair
    data = _export(client, variant)
    if gone:
        shutil.rmtree(projects.project_dir(original))
    response = restore(client, data, slug=original, replace=True)
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "backup.variant_over_original"
    found = projects.stored(original)
    assert found is None if gone else found.variant_of is None


def test_never_replaces_another_book_with_variants(client, pair):
    other = client.post("/api/projects", json={"title": "Zweites", "genre": "fantasy"}).json()
    data = {"title": "V", "branch_from": 1}
    client.post(f"/api/projects/{other['slug']}/variants", json=data)
    response = restore(client, _export(client, pair[1]), slug=other["slug"], replace=True)
    assert response.json()["detail"]["code"] == "backup.variant_over_original"


def test_notice_when_the_original_is_missing(client, pair):
    original, variant = pair
    archives = [_export(client, slug) for slug in pair]
    for slug in pair:
        shutil.rmtree(projects.project_dir(slug))
    result = restore(client, archives[1]).json()
    missing = {"code": "backup.variant_original_missing", "params": {"slug": original}}
    assert result["warnings"] == [missing]
    assert client.get(f"/api/projects/{variant}/chapters/1").json()["content"] == "Eins."
    # Once the original is back, both belong together again
    assert restore(client, archives[0]).json()["warnings"] == []
    assert [v.slug for v in projects.variants_of(original)] == [variant]
    assert new_id(original) != new_id(variant)


def test_an_older_original_does_not_reuse_ids(client, project):
    slug = project["slug"]
    write_book(slug, ["Eins."])
    old = _export(client, slug)
    shared = new_id(slug)
    data = {"title": "V", "branch_from": 2}
    variant = client.post(f"/api/projects/{slug}/variants", json=data).json()["slug"]
    assert restore(client, old, slug=slug, replace=True).status_code == 201
    assert rows(variant, "SELECT id FROM plot_threads") == [(shared,)]
    assert new_id(slug) not in (shared, new_id(variant))


def test_a_book_without_variants_keeps_counting(client, project):
    slug = project["slug"]
    first = new_id(slug)
    assert restore(client, _export(client, slug), slug=slug, replace=True).status_code == 201
    assert new_id(slug) == first + 1
