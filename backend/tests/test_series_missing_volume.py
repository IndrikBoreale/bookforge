"""A series with a volume that is not on this computer (#486): it can be deleted, and that volume
can be removed. One that is here but cannot be read is an error, never missing."""

import contextlib
import shutil
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import swap
from app.bible import store as bible
from app.config import get_settings
from app.errors import AppError, conflict
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import removal
from app.series import store as series_store
from app.series.db import connect as series_connect
from app.series.models import OverrideInput, SeriesEntityCreate
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete
from tests.helpers.backup import _export, _upload
from tests.helpers.series_delete import STATES, content, delete, refused, staging, standalone
from tests.helpers.variants import make_variant, rows, series_dump

saga = backup_helpers.saga
busy = series_delete.busy


@pytest.fixture
def three(client, busy) -> tuple[str, str, str, str]:
    """What volume 3 sees depends on its number and on volume 2."""
    series, first, second = busy
    third = client.post(f"/api/series/{series}/volumes/next", json={"title": "Das Riff"}).json()
    third = third["slug"]
    client.patch(f"/api/projects/{third}", json={"naming_rules": [f"Nur {third}"]})
    [mara] = series_bible.list_entities(series)
    override = OverrideInput(description="Jetzt blind.", attributes={})
    series_bible.set_override(series, mara.id, second, override)
    late = SeriesEntityCreate(type="character", name="Jon", description="Neu", first_volume=3)
    series_bible.create_entity(series, late)
    return series, first, second, third


def take_away(slug: str) -> Path:
    folder = projects.project_dir(slug)
    return folder.rename(folder.parent.parent / f"away-{slug}")


def unreadable(monkeypatch, slug: str, error: Exception) -> None:
    real = jsonfile.read_text

    def read(path):
        if path.parent.name == slug and path.name == projects.PROJECT_FILE:
            raise error
        return real(path)

    monkeypatch.setattr(jsonfile, "read_text", read)


def seen(slug: str) -> dict[str, str]:
    return {e.name: e.description for e in bible.list_entities(slug)}


def left(three) -> None:
    """The series is gone; the volumes that are here have what they saw with their old numbers."""
    series, first, _second, third = three
    assert not (series_store.series_root() / series).exists() and staging() == []
    assert seen(first) == {"Mara Lindqvist": ""}
    assert seen(third) == {"Mara Lindqvist": "Jetzt blind.", "Jon": "Neu"}
    for slug in (first, third):
        project = projects.stored(slug)
        assert (project.naming_rules, project.series_overrides) == ([f"Nur {slug}"], [])


def test_deleting_leaves_out_the_volume_that_is_not_here(client, three):
    away = take_away(three[2])
    before = {p: p.read_bytes() for p in away.rglob("*") if p.is_file()}
    assert delete(client, three[0]).status_code == 204
    left(three)
    [mara] = [e for e in bible.list_entities(three[1]) if e.name == "Mara Lindqvist"]
    assert rows(three[1], STATES) == [(mara.id, three[1])]
    assert {p: p.read_bytes() for p in away.rglob("*") if p.is_file()} == before


def test_a_series_without_any_volume_here_can_be_deleted(client, busy):
    for slug in busy[1:]:
        take_away(slug)
    assert delete(client, busy[0]).status_code == 204
    assert client.get("/api/series").json() == [] and staging() == []


def test_importing_the_missing_volume_creates_the_series_again(client, busy):
    """What the question before deleting says. The other volume stays the book it is by then."""
    series, first, second = busy
    archive = _export(client, second)
    shutil.rmtree(take_away(second))
    assert delete(client, series).status_code == 204
    before = content(first)
    assert _upload(client, "/api/backup/import", archive).status_code == 201
    assert series_store.get_series(series).volumes == [second]
    assert content(first) == before
    assert projects.get_project(first).series is None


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


# --- Removing the volume from the list -------------------------------------------


def test_the_series_names_the_volume_that_is_not_here(client, three):
    series, first, second, third = three
    assert client.get(f"/api/series/{series}").json()["missing_volumes"] == []
    take_away(second)
    detail = client.get(f"/api/series/{series}").json()
    assert detail["missing_volumes"] == [{"number": 2, "slug": second, "files_here": False}]
    assert [(v["number"], v["slug"]) for v in detail["volume_info"]] == [(1, first), (3, third)]


def test_a_volume_that_is_not_here_can_be_removed(client, busy):
    series, first, second = busy
    archive = _export(client, second)
    client.put(f"/api/series/{series}/volumes/{second}/summary", json={"summary": "Band 2."})
    shutil.rmtree(take_away(second))
    before = content(first)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    assert series_store.get_series(series).volumes == [first]
    assert content(first) == before
    assert "Band 2." not in "".join(series_dump(series))
    # It can come back
    assert _upload(client, "/api/backup/import", archive).status_code == 201
    assert series_store.get_series(series).volumes == [first, second]


def test_the_others_see_the_same_without_it(client, three):
    """Volume 3 is number 2 then, and what volume 2 changed for the later ones stays changed."""
    series, first, second, third = three

    def view(slug: str) -> dict[str, str]:
        return {e.name: e.description for e in series_bible.volume_entities(series, slug)}

    begins = SeriesEntityCreate(type="place", name="Riff", description="Tief", first_volume=2)
    series_bible.create_entity(series, begins)
    before = {slug: view(slug) for slug in (first, third)}
    assert before[first] == {"Mara Lindqvist": ""}
    assert before[third] == {"Mara Lindqvist": "Jetzt blind.", "Jon": "Neu", "Riff": "Tief"}
    take_away(second)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    assert {slug: view(slug) for slug in (first, third)} == before


@pytest.mark.parametrize("fails", ["list", "commit"])
def test_a_removal_that_fails_changes_nothing(client, three, fails, monkeypatch):
    series, *volumes = three
    take_away(volumes[1])
    before = series_dump(series)

    def full(*args, **kwargs):
        raise OSError(28, "disk full")

    @contextmanager
    def uncommitted(slug):
        with contextlib.suppress(ZeroDivisionError), series_connect(slug) as conn:
            yield conn
            raise ZeroDivisionError  # rolls back
        full()

    with monkeypatch.context() as patch:
        if fails == "list":
            patch.setattr(series_store, "_touch", full)
        else:
            patch.setattr(removal, "connect", uncommitted)
        with pytest.raises(OSError, match="disk full"):
            client.delete(f"/api/series/{series}/volumes/{volumes[1]}")
    assert series_store.get_series(series).volumes == volumes
    assert series_dump(series) == before


def test_an_own_description_of_the_next_volume_stays(client, three):
    series, _first, second, third = three
    mara = next(e for e in series_bible.list_entities(series) if e.name != "Jon")
    own = OverrideInput(description="Sieht wieder.", attributes={})
    series_bible.set_override(series, mara.id, third, own)
    take_away(second)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    [left_one] = series_bible.get_entity(series, mara.id).overrides
    assert (left_one.volume, left_one.description) == (third, "Sieht wieder.")


def test_only_a_volume_of_the_series_can_be_removed(client, busy):
    response = client.delete(f"/api/series/{busy[0]}/volumes/unbekannt")
    assert response.json()["detail"]["code"] == "series.volume_not_found"


# --- The repair at the next start ------------------------------------------------


def stop_before_the_volumes_change(client, three, monkeypatch) -> None:
    """Neither forth nor back, as with a full disk: the deletion is left to the next start."""

    def full(*args):
        raise OSError(28, "disk full")

    with monkeypatch.context() as patch:
        patch.setattr(projects, "replace_project", full)
        patch.setattr(bible, "delete_entity", full)
        refused(client, three, "series.not_finished", 500)


def test_the_next_start_finishes_without_the_missing_volume(client, three, monkeypatch):
    take_away(three[2])
    stop_before_the_volumes_change(client, three, monkeypatch)
    swap.recover()
    left(three)


def test_the_next_start_copes_with_a_volume_that_went_since(client, three, monkeypatch):
    stop_before_the_volumes_change(client, three, monkeypatch)
    take_away(three[2])
    swap.recover()
    left(three)


def test_the_next_start_puts_a_volume_back_before_it_leaves_the_series(client, three, monkeypatch):
    """Both wait for the start: the volume must be there when it gets what it saw."""
    stop_before_the_volumes_change(client, three, monkeypatch)
    swap._move_away(projects.project_dir(three[3]), swap.REPLACED)
    swap.recover()
    left(three)


def test_a_missing_volume_imported_meanwhile_keeps_its_series(client, three, monkeypatch):
    archive = _export(client, three[2])
    shutil.rmtree(take_away(three[2]))
    stop_before_the_volumes_change(client, three, monkeypatch)
    assert _upload(client, "/api/backup/import", archive).status_code == 201
    swap.recover()
    assert series_store.get_series(three[0]).volumes == [three[2]]
    assert seen(three[3]) == {"Mara Lindqvist": "Jetzt blind.", "Jon": "Neu"}
    assert not list((get_settings().bookforge_data / ".restore").glob("removed-*"))
