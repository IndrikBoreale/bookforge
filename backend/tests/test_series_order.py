"""Volumes that leave a series, are moved or come at the end (#491): every volume goes on seeing
the entries of the series Bible it saw, with the same descriptions. Volumes that come between
others: `test_series_joining.py`. Stopped on the way: `test_series_order_stopped.py`."""

import random

import pytest

from app.bible import store as bible
from app.projects import store as projects
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete, series_order
from tests.helpers.series_delete import take_away
from tests.helpers.series_order import add_entry, begins, describe, described, entry, view, views
from tests.helpers.variants import make_variant, rows

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three
trilogy = series_order.trilogy


def remove(client, series: str, slug: str) -> None:
    response = client.delete(f"/api/series/{series}/volumes/{slug}")
    assert response.status_code == 204, response.text


def move(client, series: str, *order: str) -> None:
    response = client.patch(f"/api/series/{series}", json={"volumes": list(order)})
    assert response.status_code == 200, response.text


def next_volume(client, series: str, title: str) -> str:
    response = client.post(f"/api/series/{series}/volumes/next", json={"title": title})
    assert response.status_code == 201, response.text
    return response.json()["slug"]


@pytest.mark.parametrize("here", [True, False], ids=["here", "not here"])
@pytest.mark.parametrize("index", [0, 1, 2])
def test_the_others_see_the_same_without_a_volume(client, trilogy, index, here):
    series, *volumes = trilogy
    before = views(series)
    slug = volumes.pop(index)
    if not here:
        take_away(slug)
    remove(client, series, slug)
    after = {v: before[v] for v in volumes}
    assert views(series) == after
    if here:  # It keeps what it saw, and its data goes along
        own = {e.name: e for e in bible.list_entities(slug)}
        assert {n: (e.description, e.attributes) for n, e in own.items()} == before[slug]
        states = rows(slug, "SELECT location, entity_id FROM entity_states WHERE chapter = 2")
        assert dict(states) == {name: own[name].id for name in before[slug]}


def test_the_entries_of_a_removed_volume_go_to_the_next_one(client, trilogy):
    series, _first, second, third = trilogy
    remove(client, series, second)
    assert begins(series)["Riff"] == third and view(series, third)["Riff"] == ("Tief.", {})


@pytest.mark.parametrize("here", [True, False], ids=["here", "not here"])
def test_removing_one_after_the_other(client, trilogy, here):
    series, first, second, third = trilogy
    before = view(series, third)
    for slug in (first, second):
        if not here:
            take_away(slug)
        remove(client, series, slug)
    assert views(series) == {third: before}


def test_a_plot_variant_of_another_volume_sees_the_same(client, trilogy):
    """It reads the series in the place of its original."""
    series, first, second, third = trilogy
    make_variant(third)
    before = view(series, "variante")
    assert before == view(series, third)
    remove(client, series, first)
    assert view(series, "variante") == before
    remove(client, series, second)
    assert view(series, "variante") == before


def test_an_entry_stays_with_the_book_it_began_in(client, trilogy):
    """Moving a volume changes the order of reading, not what belongs to which book."""
    series, first, second, third = trilogy
    before = begins(series), described(series), views(series)
    move(client, series, third, first, second)
    assert (begins(series), described(series)) == before[:2]
    # Jon comes with volume 3, which is the first one now; Mara and the harbour come after it
    assert view(series, third) == {"Jon": ("Neu", {})}
    assert view(series, first)["Mara Lindqvist"] == ("Ein Kind.", {"Alter": "9"})
    assert view(series, first).keys() == {"Jon", "Mara Lindqvist", "Hafen"}
    move(client, series, first, second, third)
    assert (begins(series), described(series), views(series)) == before


def test_a_volume_at_the_end_changes_nothing(client, trilogy):
    """It is the volume that "Erbe" was waiting for."""
    series, _first, _second, third = trilogy
    before = views(series)
    fourth = next_volume(client, series, "Das Erbe")
    book = client.post("/api/projects", json={"title": "Danach", "genre": "fantasy"}).json()["slug"]
    client.post(f"/api/series/{series}/volumes", json={"project": book})
    after = views(series)
    assert {v: after[v] for v in before} == before
    assert after[fourth] == before[third] | {"Erbe": ("Neu", {})} == after[book]


def test_saving_settings_keeps_a_volume_that_came_meanwhile(client, trilogy):
    """The series was read before the volume joined, and is written after it."""
    series, *volumes = trilogy
    read = series_store.get_series(series)
    fourth = next_volume(client, series, "Vier")
    before = views(series)
    series_store._touch(read, description="Neu beschrieben")
    now = series_store.get_series(series)
    assert (now.volumes, now.description) == ([*volumes, fourth], "Neu beschrieben")
    assert views(series) == before


def test_the_place_after_the_last_volume_moves_along(client, trilogy):
    """An entry for a volume that is still to come does not appear in one that is there."""
    series, first, second, third = trilogy
    remove(client, series, second)
    assert begins(series)["Erbe"] == 1
    move(client, series, third, first)
    assert begins(series)["Erbe"] == 1


@pytest.mark.parametrize("seed", range(6))
def test_any_order_of_changes(client, trilogy, seed):
    """Whatever is removed, added and moved: only a move changes what a volume sees, and then an
    entry and a description are still where their book is."""
    series, *_ = trilogy
    chance = random.Random(seed)
    for step in range(8):
        volumes = series_store.get_series(series).volumes
        before, books, texts = views(series), begins(series), described(series)
        kind = chance.choice(["remove", "add", "move", "write"]) if len(volumes) > 1 else "add"
        if kind == "remove":
            remove(client, series, chance.choice(volumes))
        elif kind == "add":
            next_volume(client, series, f"Band {seed}-{step}")
        elif kind == "move":
            move(client, series, *chance.sample(volumes, len(volumes)))
            assert (begins(series), described(series)) == (books, texts)
            continue
        else:
            number = chance.randint(1, len(volumes) + 1)
            name = entry(series, "Mara Lindqvist").name
            add_entry(series, f"Neu {seed}-{step}", number)
            describe(series, name, chance.choice(volumes), f"Anders {step}")
            continue
        after = views(series)
        kept = before.keys() & after.keys()
        assert {v: after[v] for v in kept} == {v: before[v] for v in kept}, kind


# --- The last volume is not on this computer (#492) -------------------------------


def with_author(client, slug: str, name: str) -> None:
    book = {"author": name, "imprint": f"Verlag {name}", "about_author": f"Über {name}"}
    assert client.patch(f"/api/projects/{slug}", json={"book": book}).status_code == 200


def add(client, series: str, how: str) -> dict:
    if how == "next":
        return projects.get_project(next_volume(client, series, "Danach")).model_dump()
    from app.book_import import service

    text = b"# Kapitel 1\n\nEs war einmal.\n\n# Kapitel 2\n\nUnd dann."
    return service.import_volume(series, "buch.md", text, "Danach").model_dump()


@pytest.mark.parametrize("how", ["next", "import"])
def test_the_series_goes_on_without_its_last_volume(client, three, how):
    series, *volumes = three
    with_author(client, volumes[0], "Ada")
    with_author(client, volumes[1], "Bea")
    take_away(volumes[2])
    project = add(client, series, how)
    assert series_store.get_series(series).volumes == [*volumes, project["slug"]]
    assert (project["volume"], project["book"]["author"]) == (4, "Bea")
    assert project["book"]["about_author"] == "Über Bea"


def test_the_series_goes_on_without_any_volume(client, three):
    series, *volumes = three
    for slug in volumes:
        take_away(slug)
    project = add(client, series, "next")
    assert (project["volume"], project["book"]["author"]) == (4, "")


@pytest.mark.parametrize("content", [None, "title: ["], ids=["missing file", "damaged"])
def test_a_last_volume_that_cannot_be_read_is_an_error(client, three, content):
    """It is here, so the author details may be in it."""
    series, *volumes = three
    file = projects.project_dir(volumes[2]) / projects.PROJECT_FILE
    file.unlink() if content is None else file.write_text(content, "utf-8")
    before = {p.name for p in projects.projects_root().iterdir()}
    try:
        response = client.post(f"/api/series/{series}/volumes/next", json={"title": "Danach"})
    except Exception as exc:  # The test client passes an unexpected error on
        assert content is not None and "YAML" in str(type(exc).__mro__)
    else:
        assert response.json()["detail"]["code"] == "series.volume_incomplete"
    assert series_store.get_series(series).volumes == volumes
    assert {p.name for p in projects.projects_root().iterdir()} == before
