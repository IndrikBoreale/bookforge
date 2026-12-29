"""After an import was accepted (M34): the volume keeps an entry that became one with an entry of
the series, whatever happens to the series, its volumes and their plot variants."""

import shutil

import pytest

from app.bible import store as bible
from app.bible.models import EntityUpdate
from app.book_import import into_series
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.series import bible as series_bible
from app.series.models import SeriesEntityUpdate
from app.timeline import store as timeline
from app.timeline.models import StateCreate
from tests.helpers import import_review as import_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.import_review import accept, existing, ids, imported, own, seen, send
from tests.helpers.series_delete import take_away
from tests.helpers.variants import make_variant

synchronous = import_helpers.synchronous
series = import_helpers.series


def reorder(client, series, *volumes) -> None:
    response = client.patch(f"/api/series/{series}", json={"volumes": list(volumes)})
    assert response.status_code == 200, response.text


def next_volume(client, series, title) -> str:
    response = client.post(f"/api/series/{series}/volumes/next", json={"title": title})
    return response.json()["slug"]


@pytest.fixture
def earlier(client, series) -> str:
    return next_volume(client, series, "Band A")


@pytest.fixture
def volume(client, series, earlier) -> str:
    """Not accepted yet; the series has an "Ivo" from the volume before."""
    slug = imported(client, series)
    existing(series, slug, name="Ivo", description="Alt", attributes={"Rang": "Junge"})
    timeline.create_state(slug, 1, StateCreate(entity_id=ids(client, slug)["Ivo"], location="Kai"))
    return slug


def ivo(series):
    return next(e for e in series_bible.list_entities(series) if e.name == "Ivo")


def views(series, *volumes) -> list[tuple[str, dict]]:
    found = [
        next(e for e in series_bible.volume_entities(series, slug) if e.name == "Ivo")
        for slug in volumes
    ]
    return [(e.description, e.attributes) for e in found]


@pytest.mark.parametrize("attributes", [{}, {"Rang": "Kapitän"}, {"Schiff": "Seeschwalbe"}])
def test_moved_up_and_back_both_see_what_they_saw(client, series, earlier, volume, attributes):
    bible.update_entity(volume, ids(client, volume)["Ivo"], EntityUpdate(attributes=attributes))
    accept(client, volume)
    before = views(series, volume, earlier)
    assert before[1] == ("Alt", {"Rang": "Junge"})
    for order in [(volume, earlier), (earlier, volume)] * 2:
        reorder(client, series, *order)
        assert views(series, volume, earlier) == before


def test_a_change_of_the_entry_shows_after_the_volume_was_moved_up(client, series, earlier, volume):
    accept(client, volume)
    reorder(client, series, volume, earlier)
    series_bible.update_entity(series, ivo(series).id, SeriesEntityUpdate(description="Vom Autor"))
    assert seen(series, volume)["Ivo"] == "Vom Autor" and seen(series, earlier)["Ivo"] == "Alt"


def test_the_volume_the_author_chose_stays(client, series, earlier, volume):
    third, fourth = (next_volume(client, series, title) for title in ("C", "D"))
    accept(client, volume)
    series_bible.update_entity(series, ivo(series).id, SeriesEntityUpdate(first_volume=3))
    reorder(client, series, earlier, volume, fourth, third)
    assert "Ivo" not in seen(series, volume)


def test_a_volume_removed_and_restored_still_holds_its_entry(client, series, earlier, volume):
    accept(client, volume)
    before = views(series, volume, earlier)
    data = _export(client, volume)
    shutil.rmtree(take_away(volume))
    assert client.delete(f"/api/series/{series}/volumes/{volume}").status_code == 204
    assert _upload(client, "/api/backup/import", data).status_code == 201
    reorder(client, series, volume, earlier)
    assert views(series, volume, earlier) == before


def test_a_variant_takes_over_states_for_its_own_entry(client, series, earlier, volume):
    chapters.create_chapter(volume, ChapterCreate(title="Zwei"))
    variant = make_variant(volume, branch_from=2).slug
    accept(client, volume)
    mine = next(e.id for e in bible.list_entities(variant) if e.name == "Ivo")
    chapters.unlock_for_fix(volume, 1)
    chapters.add_version(volume, 1, "Noch neuer.", "edited")
    chapters.mark_approved(volume, 1, "Zusammenfassung")
    response = client.post(f"/api/projects/{variant}/variants/update")
    assert response.status_code == 200, response.text
    states = timeline.list_states(variant)
    assert [(s.entity_id, s.location) for s in states] == [(mine, "Kai")]


def test_an_entry_changed_at_the_last_moment_stays_whole(client, series, volume, monkeypatch):
    remove = into_series._remove
    found = ids(client, volume)["Ivo"]

    def late(slug, entity):
        bible.update_entity(slug, entity.id, EntityUpdate(description="Vom Autor"))
        return remove(slug, entity)

    monkeypatch.setattr(into_series, "_remove", late)
    assert accept(client, volume)["kept"] == ["Ivo"]
    assert own(volume) == {"Ivo": "confirmed"}
    assert [s.entity_id for s in timeline.list_states(volume)] == [found]
    monkeypatch.undo()
    assert send(client, volume).json()["kept"] == ["Ivo"]
    assert bible.get_entity(volume, found).description == "Vom Autor"
