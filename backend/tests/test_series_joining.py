"""A volume that is imported between others of a series that is here (#491): it sees what it saw,
nothing that begins after it, and the others go on seeing what they saw."""

import contextlib
import random
import shutil
import sqlite3

import pytest

from app.backup import swap
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import recap
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete, series_order
from tests.helpers.backup import _export, _upload
from tests.helpers.series_delete import content, staging, take_away
from tests.helpers.series_order import (
    add_entry,
    begins,
    describe,
    described,
    entry,
    view,
    views,
)
from tests.helpers.variants import series_dump

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three
trilogy = series_order.trilogy


class Stopped(BaseException):
    """BookForge ends here: nothing after it runs, except what Python itself cleans up."""


def bring_back(client, data: bytes, **form) -> list[dict]:
    response = _upload(client, "/api/backup/import", data, **form)
    assert response.status_code == 201, response.text
    return response.json()["warnings"]


def leave(client, series: str, slug: str, here: bool) -> None:
    if not here:
        shutil.rmtree(take_away(slug))
    assert client.delete(f"/api/series/{series}/volumes/{slug}").status_code == 204


@pytest.mark.parametrize("here", [True, False], ids=["here", "not here"])
@pytest.mark.parametrize("index", [0, 1, 2])
def test_a_removed_volume_comes_back_as_it_was(client, trilogy, index, here):
    series, *volumes = trilogy
    slug = volumes[index]
    client.put(f"/api/series/{series}/volumes/{slug}/summary", json={"summary": "So war es."})
    before = views(series), begins(series), content(slug)[1]
    data = _export(client, slug)
    leave(client, series, slug, here)
    others = views(series)
    assert recap.get_summary(series, slug).summary == ""
    assert bring_back(client, data, replace=here) == []
    assert series_store.get_series(series).volumes == volumes
    assert (views(series), begins(series), content(slug)[1]) == before
    assert others == {v: seen for v, seen in before[0].items() if v != slug}
    assert recap.get_summary(series, slug).summary == "So war es."


def test_an_archive_from_before_the_order_was_noted(client, trilogy):
    """Neither the archive nor the series here says what its numbers stand for."""
    series, first, second, third = trilogy
    before = views(series)

    def forget() -> None:
        with contextlib.closing(
            sqlite3.connect(series_store.series_dir(series) / "series.db")
        ) as c:
            c.execute("DROP TABLE volume_order")
            c.execute("DELETE FROM schema_migrations WHERE name LIKE '%volume_order'")
            c.commit()

    forget()
    data = _export(client, second)
    leave(client, series, second, here=False)
    forget()
    bring_back(client, data)
    assert views(series) == before


@pytest.mark.parametrize("seed", range(4))
def test_leaving_and_coming_back_in_any_order(client, trilogy, seed):
    """In the end every volume sees what it saw. Archives are from a time when all were there: only
    those know the place among all others."""
    series, *volumes = trilogy
    chance = random.Random(seed)
    before = views(series), begins(series), described(series)
    archives = {slug: [_export(client, slug)] for slug in volumes}
    for _ in range(8):
        here = series_store.get_series(series).volumes
        slug = chance.choice(volumes)
        if slug not in here:
            bring_back(client, chance.choice(archives[slug]))
        elif len(here) > 1:
            if len(here) == len(volumes):
                archives[slug].append(_export(client, slug))
            leave(client, series, slug, here=False)
        now = views(series)
        assert now == {v: before[0][v] for v in now}
    for slug in volumes:
        if slug not in series_store.get_series(series).volumes:
            bring_back(client, chance.choice(archives[slug]))
    assert (views(series), begins(series)) == before[:2]


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_two_neighbours_come_back(client, trilogy, order):
    """The entries of both went to the third volume meanwhile."""
    series, *volumes = trilogy
    before = views(series)
    archives = [_export(client, slug) for slug in volumes[:2]]
    for slug in volumes[:2]:
        leave(client, series, slug, here=False)
    for index in order:
        bring_back(client, archives[index])
    assert views(series) == before


def test_an_entry_planned_far_ahead_keeps_its_place(client, trilogy):
    series, *_, third = trilogy
    add_entry(series, "Ferne", 5)
    data = _export(client, third)
    leave(client, series, third, here=False)
    bring_back(client, data)
    assert {n: b for n, b in begins(series).items() if isinstance(b, int)} == {
        "Erbe": 1,
        "Ferne": 2,
    }


def test_an_entry_planned_far_ahead_that_came_closer(client, trilogy):
    """Another volume came and went meanwhile: at least it still begins after the returning one."""
    series, *_, third = trilogy
    add_entry(series, "Ferne", 5)
    data = _export(client, third)
    leave(client, series, third, here=False)
    fourth = client.post(f"/api/series/{series}/volumes/next", json={"title": "Vier"}).json()
    leave(client, series, fourth["slug"], here=False)
    bring_back(client, data)
    assert not view(series, third).keys() & {"Erbe", "Ferne"}


def test_the_next_volume_follows_its_descriptions_again(client, trilogy):
    """It got them while the volume was away, and never had its own."""
    series, _first, second, third = trilogy
    before = described(series)
    data = _export(client, second)
    leave(client, series, second, here=False)
    assert ("Riff", third, "Tief.") in described(series)
    bring_back(client, data)
    assert described(series) == before
    describe(series, "Riff", second, "Neu.")
    assert view(series, third)["Riff"] == ("Neu.", {})


def test_it_sees_no_newer_entry_that_begins_after_it(client, trilogy):
    series, first, second, third = trilogy
    data = _export(client, second)
    leave(client, series, second, here=False)
    add_entry(series, "Später", 2)
    add_entry(series, "Von Anfang an", 1)
    before = views(series)
    bring_back(client, data)
    assert "Später" not in view(series, second) and "Von Anfang an" in view(series, second)
    assert begins(series)["Später"] == third
    after = views(series)
    assert {v: after[v] for v in (first, third)} == before


def test_its_descriptions_do_not_reach_the_others(client, trilogy):
    """The series here never heard of what the volume changed, or the author took it back."""
    series, first, second, third = trilogy
    describe(series, "Hafen", second, "Groß.", Schiffe="9")
    data = _export(client, second)
    leave(client, series, second, here=False)
    harbour = entry(series, "Hafen").id
    series_bible.delete_override(series, harbour, third)
    fourth = client.post(f"/api/series/{series}/volumes/next", json={"title": "Vier"}).json()
    before = views(series)
    assert before[third]["Hafen"] == ("Klein.", {"Schiffe": "2"})
    bring_back(client, data)
    after = views(series)
    assert after.pop(second)["Hafen"] == ("Groß.", {"Schiffe": "9"})
    assert after == before and fourth["slug"] in after


def test_what_the_series_says_by_now_is_not_overwritten(client, trilogy):
    series, first, second, third = trilogy
    data = _export(client, second)
    leave(client, series, second, here=False)
    series_bible.update_entity(
        series,
        entry(series, "Riff").id,
        series_bible.SeriesEntityUpdate(name="Klippe", description="Steil."),
    )
    describe(series, "Mara Lindqvist", third, "Weit fort.")
    describe(series, "Hafen", first, "Verlassen.")
    before = views(series)
    bring_back(client, data)
    after = views(series)
    assert after.pop(second) == {
        "Mara Lindqvist": ("Jetzt blind.", {}),
        "Klippe": ("Tief.", {}),
        "Hafen": ("Verlassen.", {}),
    }
    assert after == before


def test_descriptions_find_an_entry_with_another_number(client, trilogy):
    series, _first, second, _third = trilogy
    data = _export(client, second)
    leave(client, series, second, here=False)
    series_bible.delete_entity(series, entry(series, "Riff").id)
    add_entry(series, "Riff", 2)
    bring_back(client, data)
    assert view(series, second)["Riff"] == ("Tief.", {})


def test_a_new_series_leaves_out_the_place_of_another_book(client, trilogy):
    """Volume 1 of the archive has the slug of an unrelated book here: the others move up."""
    series, first, second, third = trilogy
    before = views(series)
    archives = [_export(client, slug) for slug in (second, third)]
    client.delete(f"/api/series/{series}")
    for slug in (second, third):
        shutil.rmtree(projects.project_dir(slug))
    for data in archives:
        bring_back(client, data)
    assert series_store.get_series(series).volumes == [second, third]
    assert views(series) == {v: before[v] for v in (second, third)}


# --- Not finished ----------------------------------------------------------------


def everything(series: str) -> tuple:
    return sorted(series_dump(series)), series_store.get_series(series).volumes


@pytest.mark.parametrize("handed_on", [True, False], ids=["handed on", "gone"])
@pytest.mark.parametrize("stopped", [True, False], ids=["stopped", "failed"])
@pytest.mark.parametrize("index", [0, 1, 2])
def test_an_unfinished_import_leaves_the_series_as_it_was(
    client, trilogy, index, stopped, handed_on, monkeypatch
):
    series, *volumes = trilogy
    slug = volumes[index]
    describe(series, "Hafen", slug, "Groß.")
    data = _export(client, slug)
    leave(client, series, slug, here=True)
    if index < 2 and not handed_on:  # What this one had changed for the next volume
        for name in ("Hafen", "Mara Lindqvist"):
            series_bible.delete_override(series, entry(series, name).id, volumes[index + 1])
    add_entry(series, "Übernächster", 4)
    before = everything(series), views(series), content(slug)

    def stop(old) -> None:
        assert (view(series, slug)["Hafen"][0], swap.is_waiting(slug)) == ("Groß.", True)
        raise Stopped if stopped else PermissionError(13, "in use")

    with monkeypatch.context() as patch:
        patch.setattr(swap, "_finish", stop)
        if stopped:
            patch.setattr(swap, "_put_back", lambda *args: None)
            with pytest.raises(Stopped):
                bring_back(client, data, replace=True)
        else:
            response = _upload(client, "/api/backup/import", data, replace=True)
            assert response.json()["detail"]["code"] == "backup.in_use"
    swap.recover()
    assert (everything(series), views(series), content(slug)) == before


@pytest.mark.parametrize("when", ["before", "after"])
def test_a_stop_while_it_joins(client, trilogy, when, monkeypatch):
    """The list of volumes decides: with the volume in it everything is there, else nothing."""
    series, first, second, third = trilogy
    data = _export(client, second)
    before = views(series)
    leave(client, series, second, here=False)
    write = series_store._write

    def stop(updated) -> None:
        if when == "after":
            write(updated)
        raise Stopped

    with monkeypatch.context() as patch:
        patch.setattr(series_store, "_write", stop)
        with pytest.raises(Stopped):
            _upload(client, "/api/backup/import", data)
    if when == "after":
        assert views(series) == before
    else:
        assert views(series) == {v: before[v] for v in (first, third)}
        # What the archive says is not used for a volume that comes some other way
        shutil.rmtree(projects.projects_root() / second, ignore_errors=True)
        bring_back(client, data)
        assert views(series) == before


def test_a_failed_import_leaves_nothing_for_later(client, trilogy, monkeypatch):
    """The book joins at the end afterwards: it has no descriptions of its own then."""
    series, first, second, third = trilogy
    leave(client, series, second, here=True)
    leave(client, series, third, here=True)
    order = [first, second, third]
    client.post(f"/api/series/{series}/volumes", json={"project": second})
    describe(series, "Hafen", second, "Groß.")
    data = _export(client, second)
    leave(client, series, second, here=True)

    def full(*args) -> None:
        raise OSError(28, "disk full")

    with monkeypatch.context() as patch:
        patch.setattr(series_store, "_write", full)
        with pytest.raises(OSError, match="disk full"):
            _upload(client, "/api/backup/import", data, replace=True)
    client.post(f"/api/series/{series}/volumes", json={"project": second})
    assert series_store.get_series(series).volumes == order[:2]
    assert not [d for d in described(series) if d[1] == second] and staging() == []
