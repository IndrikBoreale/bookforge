"""Restoring a project whose files have the longest paths Windows allows (#481): the folder an
import unpacks into is deeper than a project with a short slug."""

import os
import shutil
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import layout
from app.config import get_settings
from app.projects import store as projects
from tests.helpers.backup import _export, _rewrite, _upload
from tests.helpers.variants import dump, files

LONGEST = 259


@pytest.fixture
def slug(client) -> str:
    data = {"title": "Kurz", "slug": "k", "genre": "fantasy"}
    response = client.post("/api/projects", json=data)
    assert response.status_code == 201, response.text
    dump("k")
    return "k"


def long_file(slug: str, length: int = LONGEST) -> Path:
    """A script file whose path is `length` characters long."""
    folder = projects.project_dir(slug) / "script"
    file = folder / ("x" * (length - len(str(folder)) - 4) + ".md")
    assert len(str(file)) == length
    file.write_text("Der längste Name", "utf-8")
    return file


def import_(client, data: bytes, **form):
    return _upload(client, "/api/backup/import", data, **form)


def staging() -> list[Path]:
    return list((get_settings().bookforge_data / ".restore").iterdir())


def test_a_project_with_the_longest_path_is_restored(client, slug):
    """With the real limit on Windows, where it failed. Linux and macOS have none this short:
    there it only shows that such a project survives the way through a backup."""
    file = long_file(slug)
    data = _export(client, slug)
    before = dump(slug), files(slug)
    file.write_text("Inzwischen anders", "utf-8")
    response = import_(client, data, replace=True)
    assert response.status_code == 201, response.text
    assert file.read_text("utf-8") == "Der längste Name"
    after = files(slug)
    assert set(after) == set(before[1]) and dump(slug) == before[0]
    # The replaced project had the long path, too
    assert staging() == []


@pytest.fixture
def limited(monkeypatch) -> None:
    """The limit of Windows on every system, also where long paths are switched on."""
    monkeypatch.setattr(layout, "longest_path", lambda: LONGEST)


def test_a_path_that_is_too_long_here_is_named(client, slug, limited):
    """As a copy: its slug is longer than that of the project in the archive."""
    file = long_file(slug)
    data = _export(client, slug)
    before = files(slug)
    response = import_(client, data, slug="ein-laengerer-name")
    assert response.status_code == 400, response.text
    params = {"path": f"script/{file.name}"}
    assert response.json()["detail"] == {"code": "backup.path_too_long", "params": params}
    assert not (projects.projects_root() / "ein-laengerer-name").exists()
    assert files(slug) == before and staging() == []


def test_a_variant_with_a_file_nobody_could_open_is_not_made(client, slug, limited):
    """Its slug is longer than that of the original, and it could never be discarded."""
    file = long_file(slug, LONGEST - 2)
    before = files(slug)
    data = {"title": "Anders", "branch_from": 1}
    response = client.post(f"/api/projects/{slug}/variants", json=data)
    assert response.status_code == 400, response.text
    params = {"path": f"script/{file.name}"}
    assert response.json()["detail"] == {"code": "variants.path_too_long", "params": params}
    assert projects.variants_of(slug) == [] and files(slug) == before and staging() == []
    file.rename(file.with_name(file.name[2:]))
    assert client.post(f"/api/projects/{slug}/variants", json=data).status_code == 201


def test_the_longest_path_is_not_too_long(client, slug, limited):
    file = long_file(slug, LONGEST - 2)
    data = _export(client, slug)
    response = import_(client, data, slug="k-2")
    assert response.status_code == 201, response.text
    copy = projects.project_dir("k-2") / "script" / file.name
    assert len(str(copy)) == LONGEST and copy.read_text("utf-8") == "Der längste Name"


def test_a_name_no_system_allows_replaces_nothing(client, slug):
    """More than 255 characters, whatever the length of the whole path."""
    (projects.project_dir(slug) / "script" / "kurz.md").write_text("Kurz", "utf-8")
    data = _export(client, slug)
    before, name = files(slug), "ä" * 300 + ".md"

    def rename(member: str, content: bytes):
        if member == "manifest.json":
            return member, content.replace(b"script/kurz.md", f"script/{name}".encode())
        return member.replace("kurz.md", name), content

    response = import_(client, _rewrite(data, rename), replace=True)
    assert response.status_code == 400, response.text
    detail = {"code": "backup.path_too_long", "params": {"path": f"script/{name}"}}
    assert response.json()["detail"] == detail
    assert files(slug) == before and staging() == []


@pytest.mark.skipif(os.name != "nt", reason="Only Windows limits the length of a whole path")
@pytest.mark.parametrize("path", ["C:\\daten", "\\\\server\\share\\daten"])
def test_the_work_folder_has_no_limit_on_windows(path):
    extended = str(layout.extended(Path(path)))
    assert extended in ("\\\\?\\C:\\daten", "\\\\?\\UNC\\server\\share\\daten")
    assert layout.extended(Path(extended)) == Path(extended)


def test_a_data_folder_given_as_a_relative_path_works(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BOOKFORGE_DATA", "relative")
    get_settings.cache_clear()
    client.post("/api/projects", json={"title": "Kurz", "slug": "k", "genre": "fantasy"})
    data = _export(client, "k")
    jsonfile.write_text(projects.project_dir("k") / "script" / "neu.md", "x")
    assert import_(client, data, replace=True).status_code == 201
    assert "script/neu.md" not in files("k")
    shutil.rmtree(tmp_path / "relative", ignore_errors=True)
