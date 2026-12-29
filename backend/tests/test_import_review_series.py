"""Accepting an import (M34): the way into the series, also after a run that stopped, and names
the series already has."""

import pytest

from app.appendix import service as appendix
from app.appendix.models import StoredAppendix
from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate, Voice
from app.book_import import into_series
from app.projects.db import connect
from app.series import bible as series_bible
from app.series.models import OverrideInput, SeriesEntityUpdate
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
from tests.helpers.variants import adopt, make_variant

synchronous = import_helpers.synchronous
series = import_helpers.series
volume = import_helpers.volume


@pytest.fixture
def earlier(client, series) -> str:
    """A volume that is there before the import."""
    response = client.post(f"/api/series/{series}/volumes/next", json={"title": "Band A"})
    return response.json()["slug"]


def reorder(client, series, *volumes) -> list[dict]:
    response = client.patch(f"/api/series/{series}", json={"volumes": list(volumes)})
    assert response.status_code == 200, response.text
    return response.json()["no_longer_seen"]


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


@pytest.mark.parametrize("step", ["_describe", "remap", "_remove"])
@pytest.mark.parametrize("later", [False, True])
def test_a_second_click_finishes_a_run_that_stopped_while_two_became_one(
    client, series, earlier, monkeypatch, step, later
):
    volume = imported(client, series)
    if later:
        reorder(client, series, volume, earlier)
    found = existing(series, volume, name="Ivo", description="Alt", first_volume=1 + later)
    target = into_series.bible if step == "remap" else into_series
    with monkeypatch.context() as patch:
        stop(patch, target, step, after=2 if step == "remap" else 0)
        with pytest.raises(RuntimeError):
            accept(client, volume)
    send(client, volume)
    assert own(volume) == {} and review(client, volume)["to_move"] == 0
    assert series_bible.get_entity(series, found.id).aliases == ["Kapitän"]
    assert seen(series, volume)["Ivo"] == "Kapitän" and seen(series, earlier)["Ivo"] == "Alt"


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


def test_a_rename_to_a_name_of_the_series_brings_the_two_together(client, series, earlier):
    volume = imported(client, series)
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
    assert result["unchanged"] == ["Ivo"] and seen(series, volume)["Ivo"] == "Alt"


def test_what_the_author_wrote_for_the_volume_the_entry_begins_with_is_kept(client, series, volume):
    """Accepted, rewritten in the series Bible, then proposed again under another name."""
    accept(client, volume)
    ivo = in_series(series)["Ivo"]
    series_bible.update_entity(series, ivo.id, SeriesEntityUpdate(description="Vom Autor"))
    again = {"type": "character", "name": "Kapitän Ivo", "description": "Von Claude"}
    bible.create_entity(volume, EntityCreate(**again, status="proposed"))
    result = accept(client, volume, **{"Kapitän Ivo": {"name": "Ivo"}})
    assert result["kept"] == ["Ivo"] and in_series(series)["Ivo"].overrides == []
    assert seen(series, volume)["Ivo"] == "Vom Autor"


def test_an_alias_another_entry_has_keeps_the_entry_in_the_volume(client, series, earlier):
    volume = imported(client, series)
    existing(series, volume, name="Ivo", description="Alt")
    existing(series, volume, name="Kapitän", description="Ein anderer")
    assert accept(client, volume)["kept"] == ["Ivo"]
    [entity] = bible.list_entities(volume)
    assert entity.aliases == ["Kapitän"]


@pytest.mark.parametrize("values", [{"voice": Voice(style="knapp")}, {"always_include": True}])
def test_an_entry_that_says_more_than_the_series_can_take_stays(client, series, earlier, values):
    volume = imported(client, series)
    existing(series, volume, name="Ivo", description="Alt")
    bible.update_entity(volume, ids(client, volume)["Ivo"], EntityUpdate(**values))
    assert accept(client, volume)["kept"] == ["Ivo"]


def test_an_earlier_volume_learns_nothing_of_a_later_one(client, series, earlier):
    volume = imported(client, series)
    reorder(client, series, volume, earlier)
    known = {"description": "Alt", "attributes": {"Tot": "ja"}}
    existing(series, volume, name="Mara", first_volume=2, **known)
    accept(client, volume, Mara={"description": ""})
    first, second = (
        next(e for e in series_bible.volume_entities(series, slug) if e.name == "Mara")
        for slug in (volume, earlier)
    )
    assert (first.description, first.attributes) == ("", {})
    assert (second.description, second.attributes) == ("Alt", {"Tot": "ja"})
    # The author can still describe it for the volume it begins with now
    series_bible.update_entity(series, first.id, SeriesEntityUpdate(description="Neu"))
    assert seen(series, volume)["Mara"] == "Neu" and seen(series, earlier)["Mara"] == "Alt"


@pytest.mark.parametrize("description", ["Kapitän", ""])
def test_a_volume_moved_up_after_accepting_keeps_its_entries(client, series, earlier, description):
    volume = imported(client, series)
    entry = existing(series, volume, name="Ivo", description="Schiffsjunge")
    found = ids(client, volume)["Ivo"]
    timeline.create_state(volume, 1, StateCreate(entity_id=found, location="Hafen"))
    accept(client, volume, Ivo={"description": description})
    before = {slug: seen(series, slug)["Ivo"] for slug in (volume, earlier)}

    lost = reorder(client, series, volume, earlier)
    assert "Ivo" not in [name for row in lost if row["slug"] == volume for name in row["entries"]]
    assert {slug: seen(series, slug)["Ivo"] for slug in before} == before
    assert [s.entity_id for s in timeline.list_states(volume)] == [-entry.id]
    reorder(client, series, earlier, volume)
    assert {slug: seen(series, slug)["Ivo"] for slug in before} == before

    reorder(client, series, volume, earlier)
    client.delete(f"/api/series/{series}/volumes/{volume}")
    copies = {e.name: e.description for e in bible.list_entities(volume)}
    assert copies["Ivo"] == before[volume]
    assert seen(series, earlier)["Ivo"] == before[earlier]


@pytest.mark.parametrize("gone", [True, False])
def test_a_change_made_elsewhere_during_the_run_is_not_lost(
    client, series, earlier, monkeypatch, gone
):
    volume = imported(client, series)
    entry = existing(series, volume, name="Ivo", description="Alt")
    found = ids(client, volume)["Ivo"]
    real = into_series.bible.promote_all

    def meanwhile(*args):
        result = real(*args)
        if gone:
            bible.delete_entity(volume, found)
        else:
            bible.update_entity(volume, found, EntityUpdate(description="Vom Autor"))
        return result

    monkeypatch.setattr(into_series.bible, "promote_all", meanwhile)
    result = accept(client, volume)
    assert result["described"] == ([] if gone else ["Ivo"]) and result["kept"] == []
    assert series_bible.get_entity(series, entry.id).description == "Alt"
    assert seen(series, volume)["Ivo"] == ("Alt" if gone else "Vom Autor")


def test_the_name_in_a_translation_follows(client, series, earlier):
    volume = imported(client, series)
    entry = existing(series, volume, name="Ivo", description="Alt")
    translation = client.post(f"/api/projects/{volume}/translations").json()["slug"]
    found = ids(client, volume)["Ivo"]
    with connect(translation) as conn:
        conn.execute(
            "INSERT INTO glossary (source_id, source_name, type, name, status)"
            " VALUES (?, 'Ivo', 'character', 'Ives', 'confirmed')",
            (found,),
        )
    assert accept(client, volume)["described"] == ["Ivo"]
    with connect(translation) as conn:
        assert conn.execute("SELECT source_id, name FROM glossary").fetchall()[0][:] == (
            -entry.id,
            "Ives",
        )


def test_a_plot_variant_accepts_only_for_itself(client, series, volume):
    variant = make_variant(volume, branch_from=1).slug
    assert not review(client, variant)["in_series"]
    assert accept(client, variant)["moved"] == [] and in_series(series) == {}
    assert set(own(variant).values()) == {"confirmed"} and set(own(volume).values()) == {"proposed"}


def test_a_variant_adopted_later_brings_no_second_entry(client, series, earlier):
    volume = imported(client, series)
    existing(series, volume, name="Ivo", description="Alt")
    variant = make_variant(volume, branch_from=1).slug
    accept(client, variant, Ivo={"description": "Aus der Variante"})
    accept(client, volume)
    adopt(client, variant)
    assert "Ivo" not in own(volume) and seen(series, volume)["Ivo"] == "Kapitän"
