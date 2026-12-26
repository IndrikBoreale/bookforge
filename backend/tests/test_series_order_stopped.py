"""Removing a volume fails or is stopped (#491): the volume is in the series as before, or it is a
book of its own with everything it saw. A change of the order is there as a whole or not at all."""

import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import swap
from app.bible import store as bible
from app.config import get_settings
from app.projects import store as projects
from app.series import removal
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete, series_order
from tests.helpers.backup import _export, _upload
from tests.helpers.series_delete import content, everything, staging
from tests.helpers.series_order import begins, describe, view, views
from tests.helpers.variants import rows

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three
trilogy = series_order.trilogy
BACKEND = Path(__file__).resolve().parents[1]

# Removes the volume, and the process ends before or after the given call of a function
STOPPED = """
import os, sys
from importlib import import_module
from app.series import removal
series, volume, module, name, number, when = sys.argv[1:]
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
removal.remove_volume(series, volume)
"""
ENTRY = ("app.bible.store", "add_entity")
REMAP = ("app.relations.store", "remap")
SETTINGS = ("app.projects.store", "replace_project")
SERIES = ("app.series.store", "_write")
FINISH = ("app.series.removal", "forget_removal")


def run_until(series: str, slug: str, point) -> None:
    env = {**os.environ, "BOOKFORGE_DATA": str(get_settings().bookforge_data)}
    args = [sys.executable, "-c", STOPPED, series, slug, *map(str, point)]
    assert subprocess.run(args, cwd=BACKEND, env=env).returncode == 9


def removed(series: str, slug: str, before: dict) -> None:
    """The volume has what it saw, once and with its data, and the others see the same."""
    seen = before.pop(slug)
    assert views(series) == before and staging() == []
    own = {e.name: e for e in bible.list_entities(slug)}
    assert {name: (e.description, e.attributes) for name, e in own.items()} == seen
    states = rows(slug, "SELECT location, entity_id FROM entity_states WHERE chapter = 2")
    assert dict(states) == {name: own[name].id for name in seen}
    project = projects.stored(slug)
    assert (project.series, project.naming_rules) == (None, [f"Nur {slug}"])
    assert project.series_overrides == []


@pytest.mark.parametrize(
    "point",
    [
        (*ENTRY, 1, "before"),
        (*ENTRY, 2, "after"),
        (*REMAP, 2, "after"),
        (*SETTINGS, 1, "before"),
        (*SETTINGS, 1, "after"),
        (*SERIES, 1, "before"),
        (*SERIES, 1, "after"),
        (*FINISH, 2, "before"),
        (*FINISH, 2, "after"),
    ],
    ids=lambda point: f"{point[1]}-{point[2]}-{point[3]}",
)
def test_a_stop_while_removing_is_finished_at_the_next_start(trilogy, point):
    series, _first, second, _third = trilogy
    before = views(series)
    run_until(series, second, point)
    swap.recover()
    removed(series, second, before)


def full(*args, **kwargs) -> None:
    raise OSError(errno.ENOSPC, "disk full")


@pytest.mark.parametrize("owner,name", [(bible, "add_entity"), (projects, "replace_project")])
@pytest.mark.parametrize("calls", [0, 1])
def test_a_removal_that_fails_changes_nothing(client, trilogy, owner, name, calls, monkeypatch):
    series, _first, second, _third = trilogy
    before = everything(trilogy)
    real, done = getattr(owner, name), []

    def fail(*args, **kwargs):
        if len(done) == calls:
            full()
        done.append(args)
        return real(*args, **kwargs)

    if name == "replace_project" and calls:
        name, owner = "_write", series_store
        monkeypatch.setattr(owner, name, full)
    else:
        monkeypatch.setattr(owner, name, fail)
    with monkeypatch.context() as patch:
        patch.setattr(projects, "_write", projects._write)
        with pytest.raises(OSError, match="disk full"):
            client.delete(f"/api/series/{series}/volumes/{second}")
    monkeypatch.undo()
    assert everything(trilogy) == before and staging() == []


def stuck(client, trilogy, monkeypatch) -> None:
    """Neither forth nor back."""
    with monkeypatch.context() as patch:
        patch.setattr(projects, "replace_project", full)
        patch.setattr(bible, "delete_entity", full)
        response = client.delete(f"/api/series/{trilogy[0]}/volumes/{trilogy[2]}")
    assert response.status_code == 500
    assert response.json()["detail"]["code"] == "series.volume_not_finished"


def test_what_cannot_be_undone_is_finished_at_the_next_start(client, trilogy, monkeypatch):
    series, _first, second, _third = trilogy
    before = views(series)
    stuck(client, trilogy, monkeypatch)
    swap.recover()
    removed(series, second, before)


def test_a_second_try_finishes_it_too(client, trilogy, monkeypatch):
    series, _first, second, _third = trilogy
    before = views(series)
    stuck(client, trilogy, monkeypatch)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    removed(series, second, before)


def test_a_volume_imported_meanwhile_stays_in_the_series(client, trilogy, monkeypatch):
    series, _first, second, _third = trilogy
    before = views(series), content(second)[:2]
    data = _export(client, second)
    stuck(client, trilogy, monkeypatch)
    assert _upload(client, "/api/backup/import", data, replace=True).status_code == 201
    swap.recover()
    assert (views(series), content(second)[:2]) == before


def test_a_note_that_cannot_be_changed_still_goes(client, trilogy, monkeypatch):
    series, _first, second, _third = trilogy
    write = jsonfile.write_json

    def full_at_the_end(path, data) -> None:
        if data == removal.OVER:
            full()
        write(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(jsonfile, "write_json", full_at_the_end)
        assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    assert staging() == []


def test_a_finished_removal_is_not_repeated(client, trilogy, monkeypatch):
    """Its note could not go: what the author did with the copies since stays."""
    series, _first, second, _third = trilogy
    unlink = Path.unlink

    def locked(path, **kwargs) -> None:
        if path.name.startswith(removal.LEAVING):
            raise PermissionError(errno.EACCES, "in use")
        unlink(path, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", locked)
        assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    assert staging()
    own = {e.name: e.id for e in bible.list_entities(second)}
    bible.delete_entity(second, own["Riff"])
    client.patch(f"/api/projects/{second}/bible/{own['Hafen']}", json={"name": "Hafen neu"})
    swap.recover()
    names = {e.name for e in bible.list_entities(second)}
    assert names == {"Mara Lindqvist", "Hafen neu"} and staging() == []


def test_a_volume_that_joined_again_stays(client, trilogy, monkeypatch):
    """The note of its removal could not go, e.g. because of a virus scanner."""
    series, _first, second, _third = trilogy
    unlink = Path.unlink

    def locked(path, **kwargs) -> None:
        if path.name.startswith(removal.LEAVING):
            raise PermissionError(errno.EACCES, "in use")
        unlink(path, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", locked)
        client.delete(f"/api/series/{series}/volumes/{second}")
    assert staging()
    client.post(f"/api/series/{series}/volumes", json={"project": second})
    swap.recover()
    assert second in series_store.get_series(series).volumes and staging() == []


@pytest.mark.parametrize("then", ["restart", "retry"])
def test_an_undone_removal_is_over(client, trilogy, then, monkeypatch):
    """Its note could not go: nothing of it may be used after the author went on."""
    series, _first, second, _third = trilogy
    unlink = Path.unlink

    def locked(path, **kwargs) -> None:
        if path.name.startswith(removal.LEAVING):
            raise PermissionError(errno.EACCES, "in use")
        unlink(path, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", locked)
        patch.setattr(projects, "replace_project", full)
        with pytest.raises(OSError, match="disk full"):
            client.delete(f"/api/series/{series}/volumes/{second}")
    assert staging()
    describe(series, "Mara Lindqvist", second, "Inzwischen anders.")
    before = views(series)
    if then == "restart":
        swap.recover()
        assert views(series) == before and staging() == []
    else:
        assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
        removed(series, second, before)


def test_another_damaged_file_does_not_cost_the_note(trilogy):
    """Only the note says what the volume saw: it stays until the volume has it."""
    series, _first, second, _third = trilogy
    before = views(series)
    run_until(series, second, (*ENTRY, 1, "after"))
    file = projects.projects_root() / second / projects.PROJECT_FILE
    whole = file.read_bytes()
    file.write_bytes(b"")
    swap.recover()
    assert staging()
    file.write_bytes(whole)
    swap.recover()
    removed(series, second, before)


def test_a_locked_file_is_named(client, trilogy, monkeypatch):
    series, _first, second, _third = trilogy
    before = everything(trilogy)

    def locked(*args) -> None:
        raise PermissionError(errno.EACCES, "in use")

    with monkeypatch.context() as patch:
        patch.setattr(projects, "replace_project", locked)
        response = client.delete(f"/api/series/{series}/volumes/{second}")
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "series.volume_in_use"
    assert everything(trilogy) == before and staging() == []


def test_a_damaged_note_changes_nothing(client, trilogy):
    series, _first, second, _third = trilogy
    before = views(series)
    run_until(series, second, (*ENTRY, 1, "before"))
    [note] = (get_settings().bookforge_data / ".restore").iterdir()
    note.write_bytes(b"")
    swap.recover()
    assert views(series) == before and staging() == []


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_stop_while_moving(client, trilogy, when, monkeypatch):
    series, first, second, third = trilogy
    before, books = views(series), begins(series)
    order = [third, first, second]
    write = series_store._write

    class Stopped(BaseException):
        pass

    def stop(updated) -> None:
        if when == "after":
            write(updated)
        raise Stopped

    with monkeypatch.context() as patch:
        patch.setattr(series_store, "_write", stop)
        with pytest.raises(Stopped):
            client.patch(f"/api/series/{series}", json={"volumes": order})
    assert begins(series) == books
    if when == "after":
        assert series_store.get_series(series).volumes == order
        assert view(series, third) == {"Jon": ("Neu", {})}
    else:
        assert views(series) == before


def test_a_new_order_that_cannot_be_stored_changes_nothing(client, trilogy, monkeypatch):
    series, first, second, third = trilogy
    before = everything(trilogy)
    with monkeypatch.context() as patch:
        patch.setattr(series_store, "_write", full)
        with pytest.raises(OSError, match="disk full"):
            client.patch(f"/api/series/{series}", json={"volumes": [third, first, second]})
    assert everything(trilogy) == before
