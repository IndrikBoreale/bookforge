"""After a volume was moved the answer says which entries volumes no longer see that saw them
before (`app.series.moving`), and nothing else."""

import random

import pytest

from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete, series_order
from tests.helpers.series_delete import take_away
from tests.helpers.series_order import add_entry, views

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three
trilogy = series_order.trilogy


def change(client, series: str, **data) -> dict[str, list[str]]:
    response = client.patch(f"/api/series/{series}", json=data)
    assert response.status_code == 200, response.text
    return {v["slug"]: v["entries"] for v in response.json()["no_longer_seen"]}


def test_a_volume_moved_to_the_front_loses_what_began_before_it(client, trilogy):
    series, first, second, third = trilogy
    before = views(series)
    lost = change(client, series, volumes=[second, first, third])
    assert lost == {second: ["Mara Lindqvist", "Hafen"]}
    assert lost[second] == [name for name in before[second] if name not in views(series)[second]]


def test_moving_back_loses_nothing(client, trilogy):
    """The volume sees them again. That the other one sees less than a moment ago is a loss, too."""
    series, first, second, third = trilogy
    change(client, series, volumes=[second, first, third])
    assert change(client, series, volumes=[first, second, third]) == {first: ["Riff"]}


def test_entries_that_are_new_for_a_volume_need_no_note(client, three):
    series, first, second, third = three
    add_entry(series, "Hafen", 2)
    # Volume 3 goes ahead of 2: it loses Hafen, and what 2 sees from now on is not mentioned
    assert change(client, series, volumes=[first, third, second]) == {third: ["Hafen"]}
    assert "Jon" in views(series)[second]


def test_volumes_without_entries_of_their_own_change_nothing(client, saga):
    series, first, second = saga
    fourth = client.post(f"/api/series/{series}/volumes/next", json={"title": "Drei"}).json()
    assert change(client, series, volumes=[first, fourth["slug"], second]) == {}


def test_only_a_move_is_answered_with_a_note(client, trilogy):
    series, *volumes = trilogy
    assert change(client, series, description="Neu") == {}
    assert change(client, series, volumes=volumes) == {}
    response = client.patch(f"/api/series/{series}", json={"volumes": volumes[:2]})
    assert response.json()["detail"]["code"] == "series.volumes_mismatch"


def test_a_volume_that_is_not_here_is_named_too(client, trilogy):
    series, first, second, third = trilogy
    take_away(second)
    assert list(change(client, series, volumes=[second, first, third])) == [second]


@pytest.mark.parametrize("seed", range(3))
def test_the_note_says_what_the_views_say(client, trilogy, seed):
    series, *volumes = trilogy
    chance = random.Random(seed)
    for _ in range(6):
        before = views(series)
        chance.shuffle(volumes)
        lost = change(client, series, volumes=volumes)
        after = views(series)
        gone = {v: [n for n in before[v] if n not in after[v]] for v in volumes}
        assert lost == {v: names for v, names in gone.items() if names}
    assert series_store.get_series(series).volumes == volumes
