"""A volume that is on this computer but cannot be read or opened (#486) is an error, never missing:
neither deleting the series nor removing the volume changes anything."""

import shutil
import threading
import time

import pytest

from app import jsonfile
from app.backup import swap
from app.errors import AppError, conflict
from app.projects import store as projects
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete
from tests.helpers.series_delete import content, delete, seen, staging, standalone, take_away
from tests.helpers.variants import make_variant, series_dump

saga = backup_helpers.saga
busy = series_delete.busy


def unreadable(monkeypatch, slug: str, error: Exception) -> None:
    real = jsonfile.read_text

    def read(path):
        if path.parent.name == slug and path.name == projects.PROJECT_FILE:
            raise error
        return real(path)

    monkeypatch.setattr(jsonfile, "read_text", read)


ERRORS = [PermissionError(13, "locked"), OSError(5, "I/O error"), ValueError("damaged")]


@pytest.mark.parametrize("error", ERRORS, ids=["locked", "disk", "damaged"])
@pytest.mark.parametrize("path", ["", "/volumes/{volume}"], ids=["delete", "remove"])
def test_a_volume_that_cannot_be_read_is_not_missing(client, busy, path, error, monkeypatch):
    before = series_delete.everything(busy)
    url = f"/api/series/{busy[0]}{path.format(volume=busy[2])}"
    with monkeypatch.context() as patch:
        unreadable(patch, busy[2], error)
        try:
            assert client.delete(url).status_code in (409, 500)
        except type(error):
            pass  # The test client raises what the server answers with 500
    assert series_delete.everything(busy) == before and staging() == []


@pytest.mark.parametrize("error", ERRORS, ids=["locked", "disk", "damaged"])
def test_only_a_project_that_is_not_there_is_missing(busy, error, monkeypatch):
    with monkeypatch.context() as patch:
        unreadable(patch, busy[2], error)
        with pytest.raises(type(error)):
            series_store.volume_here(busy[2])

    def refuse(slug):
        raise conflict("some.other", slug=slug)

    with monkeypatch.context() as patch:
        patch.setattr(projects, "get_project", refuse)
        with pytest.raises(AppError, match="some.other"):
            series_store.volume_here(busy[2])
    unreadable(monkeypatch, busy[2], FileNotFoundError(2, "gone just now"))
    assert series_store.volume_here(busy[2]) is None


@pytest.mark.parametrize("path", ["", "/volumes/{volume}"], ids=["delete", "remove"])
def test_a_folder_without_its_project_file_is_not_missing(client, busy, path):
    """Taken away by a virus scanner, or not back from a cloud yet: the book is still there."""
    series, first, second = busy
    file = projects.project_dir(second) / projects.PROJECT_FILE
    away = file.rename(projects.projects_root().parent / "away.yaml")
    before = content(first)
    response = client.delete(f"/api/series/{series}{path.format(volume=second)}")
    detail = {"code": "series.volume_incomplete", "params": {"slug": second}}
    assert (response.status_code, response.json()["detail"]) == (409, detail)
    [volume] = client.get(f"/api/series/{series}").json()["missing_volumes"]
    assert volume["files_here"]
    assert content(first) == before
    away.rename(file)
    assert delete(client, series).status_code == 204
    standalone(client, *busy)


def test_an_empty_folder_is_no_volume(client, busy):
    folder = projects.project_dir(busy[2])
    take_away(busy[2])
    folder.mkdir()
    assert delete(client, busy[0]).status_code == 204


@pytest.mark.parametrize("path", ["", "/volumes/{volume}"], ids=["delete", "remove"])
def test_a_variant_of_a_missing_volume_keeps_the_series(client, busy, path):
    """It reads the series in place of its original, and would lose its settings and entries."""
    make_variant(busy[2])
    take_away(busy[2])
    before = series_dump(busy[0])
    response = client.delete(f"/api/series/{busy[0]}{path.format(volume=busy[2])}")
    detail = {"code": "variants.exist", "params": {"title": busy[2]}}
    assert (response.status_code, response.json()["detail"]) == (409, detail)
    assert series_dump(busy[0]) == before
    assert series_store.get_series(busy[0]).volumes == list(busy[1:])


@pytest.mark.parametrize("path", ["", "/volumes/{volume}"], ids=["delete", "remove"])
def test_a_volume_that_comes_back_at_the_next_start_is_not_missing(client, busy, path):
    """A replacement failed, and the way back, too: the project waits in the work folder."""
    series, first, second = busy
    swap.recover()  # The start of BookForge was before that
    old = swap._move_away(projects.project_dir(second), swap.REPLACED)
    before = content(first)
    response = client.delete(f"/api/series/{series}{path.format(volume=second)}")
    detail = {"code": "backup.not_put_back", "params": {"slug": second}}
    assert (response.status_code, response.json()["detail"]) == (409, detail)
    assert content(first) == before and old.exists()
    [volume] = client.get(f"/api/series/{series}").json()["missing_volumes"]
    assert volume["files_here"]
    swap.recover()
    assert series_store.get_series(series).volumes == [first, second]
    assert delete(client, series).status_code == 204
    standalone(client, *busy)


@pytest.mark.parametrize("path", ["", "/volumes/{volume}"], ids=["delete", "remove"])
def test_a_volume_whose_former_state_comes_back_stops_it(client, busy, path):
    """The new project could not be moved away again. The next start puts the old one back, which
    must not find its series gone."""
    series, first, second = busy
    swap.recover()
    folder = projects.project_dir(second)
    new = shutil.copytree(folder, folder.parent.parent / "new")
    swap._move_away(folder, swap.REPLACED)
    new.rename(folder)
    response = client.delete(f"/api/series/{series}{path.format(volume=second)}")
    assert response.json()["detail"]["code"] == "backup.not_put_back"
    swap.recover()
    assert series_store.get_series(series).volumes == [first, second]


def test_removing_waits_for_an_import_that_replaces_the_volume(client, busy):
    """For a moment the volume is not here."""
    series, _first, second = busy
    folder, moved = projects.project_dir(second), threading.Event()

    def replace() -> None:
        with swap.working():
            away = take_away(second)
            moved.set()
            time.sleep(0.4)
            away.rename(folder)

    thread = threading.Thread(target=replace)
    thread.start()
    moved.wait(5)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    thread.join()
    assert seen(second) == {"Mara Lindqvist": ""}
    assert projects.stored(second).naming_rules == [f"Nur {second}"]
