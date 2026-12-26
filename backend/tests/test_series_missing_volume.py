"""A series with a volume that is not on this computer (#486): it can be deleted, and that volume
can be removed. What does not count as missing: `test_series_not_missing.py`."""

import contextlib
import shutil
from contextlib import contextmanager

import pytest

from app.backup import swap
from app.bible import store as bible
from app.config import get_settings
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import order
from app.series import store as series_store
from app.series.db import connect as series_connect
from app.series.models import OverrideInput, SeriesEntityCreate
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete
from tests.helpers.backup import _export, _upload
from tests.helpers.series_delete import STATES, content, delete, refused, seen, staging, take_away
from tests.helpers.variants import rows, series_dump

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three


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

    connected = []

    @contextmanager
    def uncommitted(slug):
        """The second one: the list is written by then."""
        connected.append(slug)
        if len(connected) == 1:
            with series_connect(slug) as conn:
                yield conn
            return
        with contextlib.suppress(ZeroDivisionError), series_connect(slug) as conn:
            yield conn
            raise ZeroDivisionError  # rolls back
        full()

    with monkeypatch.context() as patch:
        if fails == "list":
            patch.setattr(series_store, "_write", full)
        else:
            patch.setattr(order, "connect", uncommitted)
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
