"""Deleting a series is stopped, or there is neither a way forth nor back: the next start finishes
it from what was noted before the first step."""

import errno
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.backup import swap
from app.bible import store as bible
from app.config import get_settings
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import store as series_store
from app.series.models import OverrideInput, SeriesEntityCreate
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete
from tests.helpers.files import lock_reads
from tests.helpers.series_delete import STATES, content, everything, refused, staging
from tests.helpers.variants import rows

saga = backup_helpers.saga
busy = series_delete.busy
BACKEND = Path(__file__).resolve().parents[1]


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


def run_until(rich, point) -> None:
    env = {**os.environ, "BOOKFORGE_DATA": str(get_settings().bookforge_data)}
    args = [sys.executable, "-c", STOPPED, rich[0], *map(str, point)]
    assert subprocess.run(args, cwd=BACKEND, env=env).returncode == 9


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
    run_until(rich, point)
    swap.recover()
    finished(client, rich)


def stop_at(rich, point) -> Path:
    """Returns the note of what was left to do."""
    run_until(rich, point)
    restore = get_settings().bookforge_data / ".restore"
    return next(restore.glob(f"*{swap.RUNNING}"))


@pytest.mark.parametrize("content_", [b"", bytes(500), b'{"plan": {"die-'])
def test_a_damaged_note_brings_the_series_back(client, rich, content_):
    """As after a power loss. Nothing says what the volumes saw, so nothing may be deleted."""
    before = everything(rich)
    stop_at(rich, (*ENTRY, 1, "before")).write_bytes(content_)
    swap.recover()
    assert everything(rich) == before and staging() == []


def test_a_damaged_note_does_not_replace_a_new_series(client, rich):
    series, first, _second = rich
    stop_at(rich, (*ENTRY, 1, "before")).write_bytes(b"")
    data = {"title": "Küstensaga", "from_project": first}
    assert client.post("/api/series", json=data).json()["slug"] == series
    swap.recover()
    assert series_store.get_series(series).volumes == [first]
    [kept] = staging()
    assert kept.startswith(swap.DISPLACED)


def test_a_locked_note_is_left_for_the_next_start(client, rich, monkeypatch):
    note = stop_at(rich, (*ENTRY, 1, "before"))
    with monkeypatch.context() as patch:
        lock_reads(patch, note.name, times=float("inf"))
        swap.recover()
    assert note.exists() and note.with_suffix("").is_dir()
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


def _stuck(client, rich, monkeypatch) -> None:
    """Volume 1 has left the series, volume 2 has not, and there is no way back."""
    real, calls = projects.replace_project, []

    def full(project) -> None:
        calls.append(project)
        if len(calls) > 1:
            raise OSError(errno.ENOSPC, "disk full")
        real(project)

    with monkeypatch.context() as patch:
        patch.setattr(projects, "replace_project", full)
        refused(client, rich, "series.not_finished", 500)


def test_finishing_keeps_the_settings_changed_meanwhile(client, rich, monkeypatch):
    _stuck(client, rich, monkeypatch)
    client.patch(f"/api/projects/{rich[1]}", json={"naming_rules": ["Danach geändert"]})
    swap.recover()
    assert projects.stored(rich[1]).naming_rules == ["Danach geändert"]
    assert projects.stored(rich[2]).naming_rules == [f"Nur {rich[2]}"]


def test_finishing_leaves_a_volume_of_another_series_alone(client, rich, monkeypatch):
    """Its references with the same numbers mean entries of that series by then."""
    _stuck(client, rich, monkeypatch)
    _series, first, second = rich
    assert client.post("/api/series", json={"title": "Andere", "from_project": first}).is_success
    client.post(f"/api/series/andere/volumes/{first}/promote")
    client.patch(f"/api/projects/{first}", json={"naming_rules": ["Eigene"]})
    before = content(first)
    assert before[1][0][0] < 0
    swap.recover()
    assert content(first) == before and staging() == []
    assert {e.name for e in bible.list_entities(second)} == {"Jon", "Mara Lindqvist"}
