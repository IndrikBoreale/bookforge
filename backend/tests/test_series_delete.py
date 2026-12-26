"""Deleting a series (#478): it goes as a whole and its volumes keep what they saw, or nothing
changes. Folders are locked by `Moves` as on Windows."""

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import swap
from app.bible import store as bible
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import store as series_store
from app.series.models import OverrideInput, SeriesEntityCreate
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete
from tests.helpers.files import ALWAYS, Moves, lasting
from tests.helpers.series_delete import (
    STATES,
    content,
    delete,
    everything,
    refused,
    staging,
    standalone,
)
from tests.helpers.variants import rows

saga = backup_helpers.saga
busy = series_delete.busy
BACKEND = Path(__file__).resolve().parents[1]


def broken(*args) -> None:
    raise PermissionError(13, "locked")


def test_waits_until_a_file_is_closed(client, busy):
    """With the real lock of Windows; Linux moves the folder all the same."""
    opened = threading.Event()

    def read() -> None:
        with (series_store.series_dir(busy[0]) / "series.yaml").open("rb"):
            opened.set()
            time.sleep(0.7)

    reader = threading.Thread(target=read)
    reader.start()
    opened.wait(5)
    response = delete(client, busy[0])
    reader.join()
    assert response.status_code == 204, response.text
    standalone(client, *busy)
    assert staging() == []


def test_waits_until_the_folder_can_be_moved(client, busy, monkeypatch):
    Moves(monkeypatch, failing=[1])
    assert delete(client, busy[0]).status_code == 204
    standalone(client, *busy)
    assert staging() == []


def test_a_series_that_stays_in_use_keeps_its_volumes(client, busy, monkeypatch, caplog):
    before = everything(busy)
    Moves(monkeypatch, failing=ALWAYS)
    response = delete(client, busy[0])
    assert response.status_code == 409
    detail = {"code": "series.in_use", "params": {"title": "Küstensaga"}}
    assert response.json()["detail"] == detail
    assert everything(busy) == before and staging() == [] and "in use" in caplog.text


@pytest.mark.parametrize("error", [PermissionError(13, "locked"), RuntimeError("broken")])
@pytest.mark.parametrize("step", ["entry", "references", "settings"])
@pytest.mark.parametrize("volume", [0, 1])
def test_a_step_that_fails_brings_the_series_back_as_a_whole(
    client, busy, step, volume, error, monkeypatch
):
    before, slug = everything(busy), busy[1 + volume]
    owner, name = {
        "entry": (bible, "create_entity"),
        "references": (series_bible.glossary, "remap"),
        "settings": (projects, "replace_project"),
    }[step]
    real, failed = getattr(owner, name), []

    def fail(target, *args):
        if not failed and slug in (target, getattr(target, "slug", None)):
            failed.append(target)
            raise error
        return real(target, *args)

    monkeypatch.setattr(owner, name, fail)
    if isinstance(error, PermissionError):
        refused(client, busy)
    else:
        with pytest.raises(RuntimeError):
            delete(client, busy[0])
    assert failed and everything(busy) == before and staging() == []
    # That step was the only obstacle
    assert delete(client, busy[0]).status_code == 204
    standalone(client, *busy)


def test_a_folder_that_cannot_be_disposed_of_brings_the_series_back(client, busy, monkeypatch):
    """Neither its marker nor the folder can go: the next start would bring back the series."""
    before = everything(busy)
    Moves(monkeypatch, failing=lasting(2))
    real = type(projects.projects_root()).unlink

    def unlink(path, *args, **kwargs):
        if path.name.endswith(swap.RUNNING) and everything_moved():
            raise PermissionError(13, "locked")
        return real(path, *args, **kwargs)

    def everything_moved() -> bool:
        return not (series_store.series_root() / busy[0]).exists()

    monkeypatch.setattr(type(projects.projects_root()), "unlink", unlink)
    refused(client, busy)
    monkeypatch.undo()
    assert everything(busy) == before


def test_a_series_that_cannot_come_back_does_so_at_the_next_start(client, busy, monkeypatch):
    before = everything(busy)
    with monkeypatch.context() as patch:
        Moves(patch, failing=range(2, 1000))
        patch.setattr(projects, "replace_project", broken)
        refused(client, busy, "series.not_put_back", 500)
    assert client.get("/api/series").json() == []
    swap.recover()
    assert everything(busy) == before and staging() == []


def test_a_series_that_was_made_anew_meanwhile_is_not_replaced(client, busy, monkeypatch):
    """The author went on although the series could not come back: every volume keeps the series
    it has by then, the others keep what they saw, and the old series is kept aside."""
    series, first, second = busy
    with monkeypatch.context() as patch:
        Moves(patch, failing=range(2, 1000))
        patch.setattr(projects, "replace_project", broken)
        refused(client, busy, "series.not_put_back", 500)
    data = {"title": "Küstensaga", "from_project": first}
    assert client.post("/api/series", json=data).json()["slug"] == series
    swap.recover()
    assert series_store.get_series(series).volumes == [first]
    [kept] = staging()
    assert kept.startswith(swap.DISPLACED)
    alone = projects.get_project(second)
    assert (alone.series, alone.naming_rules) == (None, [f"Nur {second}"])
    [mara] = bible.list_entities(second)
    assert rows(second, STATES) == [(mara.id, second)]


def test_a_volume_that_joined_another_series_meanwhile_stays_there(client, busy, monkeypatch):
    series, first, second = busy
    with monkeypatch.context() as patch:
        Moves(patch, failing=range(2, 1000))
        patch.setattr(projects, "replace_project", broken)
        refused(client, busy, "series.not_put_back", 500)
    data = {"title": "Andere", "from_project": second}
    assert client.post("/api/series", json=data).status_code == 201
    swap.recover()
    assert series_store.get_series(series).volumes == [first]
    assert series_store.get_series("andere").volumes == [second]


def test_a_stop_after_deleting_does_not_bring_it_back(client, busy, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(swap.shutil, "rmtree", lambda *args, **kwargs: None)
        assert delete(client, busy[0]).status_code == 204
    swap.recover()
    standalone(client, *busy)


def test_every_volume_keeps_what_it_saw_before_the_first_one_left(client, saga):
    """An entry from volume 2 on, and a description volume 1 set for the later ones."""
    series, first, second = saga
    [mara] = series_bible.list_entities(series)
    override = OverrideInput(description="Jetzt blind.", attributes={})
    series_bible.set_override(series, mara.id, first, override)
    late = SeriesEntityCreate(type="character", name="Jon", first_volume=2)
    series_bible.create_entity(series, late)
    assert delete(client, series).status_code == 204
    found = {e.name: e.description for e in bible.list_entities(second)}
    assert found == {"Mara Lindqvist": "Jetzt blind.", "Jon": ""}
    assert [e.name for e in bible.list_entities(first)] == ["Mara Lindqvist"]


def test_a_volume_that_is_not_here_changes_nothing(client, busy):
    series, first, second = busy
    folder = projects.project_dir(second)
    away = folder.rename(folder.parent.parent / "away")
    before = content(first)
    refused(client, busy, "project.not_found", 404)
    assert content(first) == before
    away.rename(folder)
    assert series_store.get_series(series).volumes == [first, second]


def test_a_locked_database_of_a_volume_changes_nothing(client, busy, monkeypatch):
    before = everything(busy)

    def locked(*args):
        error = sqlite3.OperationalError("database is locked")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(bible, "create_entity", locked)
        refused(client, busy)
    assert everything(busy) == before and staging() == []


def test_a_file_of_the_series_that_cannot_be_read_changes_nothing(client, busy, monkeypatch):
    before = everything(busy)
    with monkeypatch.context() as patch:
        patch.setattr(jsonfile, "read_text", broken)
        refused(client, busy)
    assert everything(busy) == before
