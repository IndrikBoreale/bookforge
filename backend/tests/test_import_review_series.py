"""Accepting an import (M34): the way into the series, also after a run that stopped, and names
the series already has."""

import pytest

from app.appendix import service as appendix
from app.appendix.models import StoredAppendix
from app.book_import import into_series
from app.projects.db import connect
from app.series import bible as series_bible
from app.series.models import OverrideInput
from app.timeline import store as timeline
from app.timeline.models import StateCreate
from tests.helpers import import_review as import_helpers
from tests.helpers.import_review import (
    accept,
    existing,
    ids,
    imported,
    in_series,
    own,
    review,
    seen,
    send,
    stop,
)

synchronous = import_helpers.synchronous
series = import_helpers.series
volume = import_helpers.volume

# --- An interrupted run ----------------------------------------------------------------------


def test_a_second_click_finishes_a_run_that_stopped_before_the_series(
    client, series, volume, monkeypatch
):
    with monkeypatch.context() as patch:
        stop(patch, series_bible, "promote_all")
        with pytest.raises(RuntimeError):
            accept(client, volume)
    assert set(own(volume).values()) == {"confirmed"}
    data = review(client, volume)
    assert (data["entries"], data["to_move"]) == ([], 3)
    assert len(send(client, volume).json()["moved"]) == 3
    assert own(volume) == {} and review(client, volume)["to_move"] == 0


def test_a_second_click_finishes_a_run_that_stopped_within_an_entry(
    client, series, volume, monkeypatch
):
    """The series has the entry already, the volume still has its own."""
    with monkeypatch.context() as patch:
        stop(patch, series_bible, "remap", after=1)
        with pytest.raises(RuntimeError):
            accept(client, volume)
    assert len(in_series(series)) == len(own(volume)) == 2
    result = send(client, volume).json()
    assert len(result["moved"]) == 2 and result["described"] == result["kept"] == []
    assert len(in_series(series)) == 3 and own(volume) == {}
    assert all(not e.overrides for e in in_series(series).values())


@pytest.mark.parametrize("step", ["update_entity", "set_override", "remap"])
def test_a_second_click_finishes_a_run_that_stopped_while_two_became_one(
    client, series, volume, monkeypatch, step
):
    found = existing(series, volume, name="Ivo", description="Alt")
    with monkeypatch.context() as patch:
        stop(patch, into_series.bible, step, after=2 if step == "remap" else 0)
        with pytest.raises(RuntimeError):
            accept(client, volume)
    send(client, volume)
    assert own(volume) == {} and review(client, volume)["to_move"] == 0
    entry = series_bible.get_entity(series, found.id)
    assert entry.aliases == ["Kapitän"] and seen(series, volume)["Ivo"] == "Kapitän"


# --- Names the series already has -------------------------------------------------------------


def test_a_name_of_the_series_is_described_anew_from_this_volume_on(client, series):
    first = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band 1"}).json()
    volume = imported(client, series)
    third = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band 3"}).json()
    entry = existing(series, volume, name="Ivo", description="Schiffsjunge")
    own_id = ids(client, volume)["Ivo"]
    timeline.create_state(volume, 1, StateCreate(entity_id=own_id, location="Hafen"))

    result = accept(client, volume)
    assert result["described"] == ["Ivo"] and result["kept"] == []
    assert own(volume) == {} and in_series(series)["Ivo"].aliases == ["Kapitän"]
    assert seen(series, first["slug"])["Ivo"] == "Schiffsjunge"
    assert seen(series, volume)["Ivo"] == seen(series, third["slug"])["Ivo"] == "Kapitän"
    assert [s.entity_id for s in timeline.list_states(volume)] == [-entry.id]


def test_a_rename_to_a_name_of_the_series_brings_the_two_together(client, series, volume):
    existing(series, volume, name="Mara Lind", description="Kind")
    result = accept(client, volume, Mara={"name": "Mara Lind"})
    assert result["described"] == ["Mara Lind"]
    assert seen(series, volume)["Mara Lind"] == "Fischerin"


def test_a_later_volume_keeps_the_description_it_had(client, series):
    """Volume 2 was written here before volume 1 was imported and moved up."""
    later = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band 2"}).json()
    volume = imported(client, series)
    client.patch(f"/api/series/{series}", json={"volumes": [volume, later["slug"]]})
    existing(series, volume, name="Mara", description="Hafenmeisterin", first_volume=2)
    assert accept(client, volume)["described"] == ["Mara"]
    assert in_series(series)["Mara"].first_volume == 1
    assert seen(series, volume)["Mara"] == "Fischerin"
    assert seen(series, later["slug"])["Mara"] == "Hafenmeisterin"


@pytest.mark.parametrize(
    "values",
    [
        {"name": "Bootsmann", "aliases": ["ivo"]},  # Only an alias
        {"name": "Kapitän"},
        {"name": "Ivo", "type": "place"},  # Something else with that name
        {"name": "Ivo", "first_volume": 5},  # Planned for a volume still to come
    ],
)
def test_an_entry_that_only_clashes_stays_in_the_volume(client, series, volume, values):
    entry = existing(series, volume, description="Alt", **values)
    result = accept(client, volume)
    assert result["kept"] == ["Ivo"] and sorted(result["moved"]) == ["Mara", "Skarvik"]
    assert own(volume) == {"Ivo": "confirmed"}
    assert series_bible.get_entity(series, entry.id) == entry
    assert review(client, volume)["to_move"] == 0


def test_a_description_the_author_wrote_for_this_volume_is_kept(client, series, volume):
    entry = existing(series, volume, name="Ivo", description="Alt")
    series_bible.set_override(series, entry.id, volume, OverrideInput(description="Vom Autor"))
    assert accept(client, volume)["kept"] == ["Ivo"]
    assert seen(series, volume)["Ivo"] == "Vom Autor" and own(volume) == {"Ivo": "confirmed"}


def test_an_entry_stays_if_the_volume_stores_the_same_for_both(client, series, volume):
    entry = existing(series, volume, name="Ivo", description="Alt")
    mara = existing(series, volume, name="Mara", description="Alt")
    found = ids(client, volume)
    for name in ("Ivo", "Skarvik"):
        timeline.create_state(volume, 1, StateCreate(entity_id=found[name], location="Hafen"))
    timeline.remap(volume, found["Skarvik"], -entry.id)
    texts = {found["Mara"]: "Neu", -mara.id: "Alt"}
    appendix.store.save(volume, StoredAppendix(texts=texts))
    assert accept(client, volume)["kept"] == ["Ivo", "Mara"]
    with connect(volume) as conn:
        assert conn.execute("SELECT count(*) FROM entity_states").fetchone()[0] == 2
    assert appendix.store.load(volume).texts == texts


def test_an_empty_description_does_not_blank_the_one_of_the_series(client, series, volume):
    existing(series, volume, name="Ivo", description="Alt")
    result = accept(client, volume, Ivo={"description": ""})
    assert "Ivo" in result["moved"] and seen(series, volume)["Ivo"] == "Alt"
