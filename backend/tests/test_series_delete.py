"""Deleting a series (#478): it goes as a whole and its volumes keep what they saw, or nothing
changes. Folders are locked by `Moves` as on Windows."""

import errno
import os
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import swap
from app.bible import store as bible
from app.config import get_settings
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import store as series_store
from app.series.models import OverrideInput, SeriesEntityCreate
from tests.helpers import backup as backup_helpers
from tests.helpers.files import ALWAYS, Moves, lasting
from tests.helpers.variants import add_rows, files, rows, series_dump

saga = backup_helpers.saga
BACKEND = Path(__file__).resolve().parents[1]
STATES = "SELECT entity_id, location FROM entity_states"


@pytest.fixture
def busy(client, saga) -> tuple[str, str, str]:
    """Both volumes have data about Mara, an entry of the series, and settings of their own."""
    series, *volumes = saga
    [mara] = series_bible.list_entities(series)
    for slug in volumes:
        client.post(f"/api/projects/{slug}/chapters", json={"title": "Eins"})
        add_rows(slug, "entity_states", {"chapter": 1, "entity_id": -mara.id, "location": slug})
        client.patch(f"/api/projects/{slug}", json={"naming_rules": [f"Nur {slug}"]})
    return saga


def content(slug: str) -> tuple:
    """Without the counters of SQLite: an entry added and removed again may use up an ID."""
    entries = [e.model_dump() for e in bible.list_entities(slug)]
    texts = {k: v for k, v in files(slug).items() if not k.startswith("project.db")}
    return entries, rows(slug, STATES), texts, projects.stored(slug)


def everything(saga) -> tuple:
    series, *volumes = saga
    folder = series_store.series_dir(series)
    return (
        (folder / "series.yaml").read_text("utf-8"),
        series_dump(series),
        [content(slug) for slug in volumes],
    )


def staging() -> list[str]:
    return [p.name for p in (projects.projects_root().parent / ".restore").glob("*")]


def delete(client, series: str):
    return client.delete(f"/api/series/{series}")


def standalone(client, series: str, *volumes: str) -> None:
    """The series is gone, and its volumes kept their settings, Mara and what they say of her."""
    assert client.get("/api/series").json() == []
    assert not (series_store.series_root() / series).exists()
    for slug in volumes:
        project = projects.get_project(slug)
        assert (project.series, project.naming_rules) == (None, [f"Nur {slug}"])
        [mara] = bible.list_entities(slug)
        assert rows(slug, STATES) == [(mara.id, slug)]


def refused(client, busy, code: str = "series.in_use", status: int = 409) -> None:
    response = delete(client, busy[0])
    assert response.status_code == status, response.text
    assert response.json()["detail"]["code"] == code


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
    it has by then, and the old one is kept aside."""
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
    assert kept.startswith(swap.DISPLACED) and projects.get_project(second).series is None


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


# --- Stopped, or neither forth nor back ----------------------------------------------------


@pytest.fixture
def rich(client, busy) -> tuple[str, str, str]:
    """What volume 2 sees depends on its number and on volume 1."""
    series, first, _second = busy
    [mara] = series_bible.list_entities(series)
    override = OverrideInput(description="Jetzt blind.", attributes={})
    series_bible.set_override(series, mara.id, first, override)
    late = SeriesEntityCreate(type="character", name="Jon", description="Wichtig", first_volume=2)
    series_bible.create_entity(series, late)
    return busy


def finished(client, rich) -> None:
    series, first, second = rich
    assert client.get("/api/series").json() == [] and staging() == []
    assert not (series_store.series_root() / series).exists()
    seen = {first: {"Mara Lindqvist": "Jetzt blind."}}
    seen[second] = {**seen[first], "Jon": "Wichtig"}
    for slug, entries in seen.items():
        found = {e.name: e for e in bible.list_entities(slug)}
        assert {name: e.description for name, e in found.items()} == entries
        assert rows(slug, STATES) == [(found["Mara Lindqvist"].id, slug)]
        assert projects.stored(slug).naming_rules == [f"Nur {slug}"]
        assert projects.stored(slug).series_overrides == []


# Deletes the series, and the process ends before or after the given call of a function
STOPPED = """
import os, sys
from importlib import import_module
from app.series import removal
series, module, name, number, when = sys.argv[1:]
owner = import_module(module)
real, calls = getattr(owner, name), []
def stop(*args, **kwargs):
    calls.append(args)
    last = len(calls) == int(number)
    if last and when == "before":
        os._exit(9)
    result = real(*args, **kwargs)
    if last:
        os._exit(9)
    return result
setattr(owner, name, stop)
removal.delete_series(series)
"""
ENTRY = ("app.bible.store", "create_entity")
REMAP = ("app.relations.store", "remap")
SETTINGS = ("app.projects.store", "replace_project")
FINISH = ("app.backup.swap", "_finish")


@pytest.mark.parametrize(
    "point",
    [
        (*ENTRY, 1, "after"),
        (*SETTINGS, 1, "before"),
        (*SETTINGS, 1, "after"),
        (*ENTRY, 2, "after"),
        (*REMAP, 3, "after"),
        (*SETTINGS, 2, "after"),
        (*FINISH, 1, "before"),
        (*FINISH, 1, "after"),
    ],
    ids=lambda point: f"{point[1]}-{point[2]}-{point[3]}",
)
def test_a_stop_while_deleting_is_finished_at_the_next_start(client, rich, point):
    """Every volume gets what it saw when the author deleted the series, whatever was done."""
    env = {**os.environ, "BOOKFORGE_DATA": str(get_settings().bookforge_data)}
    args = [sys.executable, "-c", STOPPED, rich[0], *map(str, point)]
    assert subprocess.run(args, cwd=BACKEND, env=env).returncode == 9
    swap.recover()
    finished(client, rich)


@pytest.mark.parametrize("volume", [0, 1])
def test_what_cannot_be_undone_is_finished_at_the_next_start(client, rich, volume, monkeypatch):
    """A full disk: the deletion stops, and the way back does, too."""
    real, calls = projects.replace_project, []

    def full(project) -> None:
        calls.append(project)
        if len(calls) > volume:
            raise OSError(errno.ENOSPC, "disk full")
        real(project)

    with monkeypatch.context() as patch:
        patch.setattr(projects, "replace_project", full)
        patch.setattr(bible, "delete_entity", full)
        refused(client, rich, "series.not_finished", 500)
    # Something the author changes in between is not taken back
    client.patch(f"/api/projects/{rich[1]}", json={"title": "Neuer Titel"})
    swap.recover()
    finished(client, rich)
    assert projects.get_project(rich[1]).title == "Neuer Titel"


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
