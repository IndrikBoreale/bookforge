"""New descriptions for entries of the series after an import (M34): from this volume on, and never
over what the author wrote."""

import shutil

import pytest

from app.bible import store as bible
from app.bible.models import EntityCreate, Voice
from app.book_import import into_series
from app.series import bible as series_bible
from app.series.db import connect
from app.series.models import OverrideInput, SeriesEntityUpdate
from tests.helpers import import_review as import_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.import_review import (
    accept_page,
    analyse,
    existing,
    imported,
    in_series,
    review,
    seen,
    send,
    stop,
)
from tests.helpers.series_delete import take_away
from tests.helpers.variants import adopt, branch

synchronous = import_helpers.synchronous
series = import_helpers.series

NEW = "Hafenmeisterin"


def next_volume(client, series, title) -> str:
    response = client.post(f"/api/series/{series}/volumes/next", json={"title": title})
    return response.json()["slug"]


def reorder(client, series, *volumes) -> None:
    response = client.patch(f"/api/series/{series}", json={"volumes": list(volumes)})
    assert response.status_code == 200, response.text


@pytest.fixture
def earlier(client, series) -> str:
    return next_volume(client, series, "Band A")


@pytest.fixture
def volume(client, series, earlier) -> str:
    slug = imported(client, series)
    existing(series, slug, name="Runa", description="Lotsin", attributes={"Alter": "40"})
    return slug


def suggested(client, volume) -> dict:
    page = analyse(client, volume, series=[("runa", NEW), ("Niemand", "x"), ("Runa", "zweimal")])
    [change] = page["series_changes"]
    return change


def test_it_applies_from_this_volume_on(client, series, earlier, volume):
    later = next_volume(client, series, "Band C")
    change = suggested(client, volume)
    runa = in_series(series)["Runa"]
    assert (change["id"], change["before"], change["description"]) == (-runa.id, "Lotsin", NEW)
    result = accept_page(client, volume)
    assert (result["accepted"], result["described"]) == (4, ["Runa"])
    assert [seen(series, v)["Runa"] for v in (earlier, volume, later)] == ["Lotsin", NEW, NEW]
    entry = next(e for e in series_bible.volume_entities(series, volume) if e.name == "Runa")
    assert entry.attributes == {"Alter": "40"}
    page = review(client, volume)
    assert (page["series_changes"], page["can_analyse"]) == ([], False)


def test_a_rejected_one_is_not_shown_again(client, series, earlier, volume):
    suggested(client, volume)
    assert client.get(f"/api/projects/{volume}/import").json()["to_review"] == 4
    result = accept_page(client, volume, "Runa")
    assert (result["accepted"], result["rejected"]) == (3, 1)
    assert seen(series, volume)["Runa"] == "Lotsin"
    assert review(client, volume)["series_changes"] == []


def test_one_the_page_did_not_show_stays(client, series, earlier, volume):
    suggested(client, volume)
    send(client, volume)
    assert len(review(client, volume)["series_changes"]) == 1


def test_the_author_can_edit_it(client, series, earlier, volume):
    change = suggested(client, volume)
    send(client, volume, accept_series=[{"id": change["id"], "description": " Vom Autor "}])
    assert seen(series, volume)["Runa"] == "Vom Autor"


@pytest.mark.parametrize("own", [True, False])
def test_what_the_author_wrote_meanwhile_is_kept(client, series, earlier, volume, own):
    """For this volume, or for the entry itself: Claude's text was about another one."""
    change = suggested(client, volume)
    if own:
        data = OverrideInput(description="Vom Autor")
        series_bible.set_override(series, -change["id"], volume, data)
    else:
        data = SeriesEntityUpdate(description="Vom Autor")
        series_bible.update_entity(series, -change["id"], data)
    assert review(client, volume)["series_changes"] == []
    result = send(client, volume, accept_series=[{"id": change["id"]}]).json()
    assert (result["described"], result["skipped"]) == ([], [change["id"]])
    assert seen(series, volume)["Runa"] == "Vom Autor"


def test_an_entry_that_begins_here_or_later_is_not_suggested(client, series, earlier):
    volume = imported(client, series)
    existing(series, volume, name="Runa", description="Lotsin", first_volume=2)
    existing(series, volume, name="Ole", description="Koch", first_volume=3)
    page = analyse(client, volume, series=[("Runa", NEW), ("Ole", NEW)])
    assert page["series_changes"] == []


def test_accepting_after_an_interruption(client, series, earlier, volume, monkeypatch):
    suggested(client, volume)
    with monkeypatch.context() as patch:
        stop(patch, into_series, "describe_anew")
        with pytest.raises(RuntimeError):
            accept_page(client, volume)
    assert accept_page(client, volume)["described"] == ["Runa"]
    assert seen(series, volume)["Runa"] == NEW


@pytest.mark.parametrize("accepted", [True, False])
def test_the_volume_moved_up(client, series, earlier, volume, accepted):
    """After accepting both volumes see what they saw. Before, the entry is not visible there any
    more, so there is nothing to describe."""
    suggested(client, volume)
    if accepted:
        accept_page(client, volume)
    reorder(client, series, volume, earlier)
    assert seen(series, earlier)["Runa"] == "Lotsin"
    if accepted:
        assert seen(series, volume)["Runa"] == NEW
    else:
        assert review(client, volume)["series_changes"] == []
        accept_page(client, volume)
        assert "Runa" not in seen(series, volume)
        assert seen(series, earlier)["Runa"] == "Lotsin"
    reorder(client, series, earlier, volume)
    assert seen(series, earlier)["Runa"] == "Lotsin"
    assert seen(series, volume)["Runa"] == (NEW if accepted else "Lotsin")


def test_a_restored_backup_still_has_its_suggestions(client, series, earlier, volume):
    before = suggested(client, volume)
    archive = _export(client, volume)
    shutil.rmtree(take_away(volume))
    assert client.delete(f"/api/series/{series}/volumes/{volume}").status_code == 204
    assert _upload(client, "/api/backup/import", archive).status_code == 201
    page = review(client, volume)
    assert (len(page["entries"]), page["series_changes"]) == (3, [before])
    accept_page(client, volume)
    assert (seen(series, earlier)["Runa"], seen(series, volume)["Runa"]) == ("Lotsin", NEW)


def test_adopting_a_variant_keeps_an_entry_of_the_volume_with_the_same_name(
    client, series, earlier
):
    volume = imported(client, series)
    data = EntityCreate(type="character", name="Runa", voice=Voice(style="Knapp"))
    bible.create_entity(volume, data)
    existing(series, volume, name="Runa", description="Lotsin")
    analyse(client, volume, series=[("Runa", NEW)])
    result = accept_page(client, volume)
    assert (result["kept"], result["described"]) == (["Runa"], ["Runa"])
    adopt(client, branch(client, volume, branch_from=2))
    [runa] = [e for e in bible.list_entities(volume) if e.name == "Runa"]
    assert runa.voice.style == "Knapp"


def test_nor_does_adopting_take_an_alias_from_it(client, series, earlier):
    volume = imported(client, series)
    bible.create_entity(volume, EntityCreate(type="character", name="Runa Lind", aliases=["Runa"]))
    existing(series, volume, name="Runa", description="Lotsin")
    analyse(client, volume, series=[("Runa", NEW)])
    accept_page(client, volume)
    adopt(client, branch(client, volume, branch_from=2))
    assert [(e.name, e.aliases) for e in bible.list_entities(volume)] == [("Runa Lind", ["Runa"])]


def test_adopting_after_the_original_accepted_joins_the_entry(client, series, earlier):
    """Also if another entry of the volume has an alias of it."""
    volume = imported(client, series)
    data = {"type": "character", "name": "Skipper", "aliases": ["Käpt'n"], "status": "proposed"}
    bible.create_entity(volume, EntityCreate(**data))
    existing(series, volume, name="Ivo", aliases=["Käpt'n"], description="Alt")
    variant = branch(client, volume, branch_from=2)
    result = accept_page(client, volume)
    assert (result["kept"], result["described"]) == (["Skipper"], ["Ivo"])
    adopt(client, variant)
    assert {e.name for e in bible.list_entities(volume)} == {"Skipper"}


def test_a_restored_volume_only_describes_what_it_described(client, series, earlier, volume):
    suggested(client, volume)
    accept_page(client, volume)
    archive = _export(client, volume)
    shutil.rmtree(take_away(volume))
    client.delete(f"/api/series/{series}/volumes/{volume}")
    assert _upload(client, "/api/backup/import", archive).status_code == 201
    runa = in_series(series)["Runa"].id
    with connect(series) as conn:
        row = conn.execute("SELECT described FROM entity_holders WHERE entity_id = ?", (runa,))
        assert [tuple(r) for r in row] == [(1,)]
    reorder(client, series, volume, earlier)
    assert (seen(series, earlier)["Runa"], seen(series, volume)["Runa"]) == ("Lotsin", NEW)
