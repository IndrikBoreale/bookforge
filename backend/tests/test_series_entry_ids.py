"""What a volume stores for a Story Bible entry follows the entry into the series Bible and
back: its own appendix text, its exclusion and the clarifying question answered about it (#375)."""

import pytest

from app.appendix import service as appendix
from app.appendix.models import AppendixSettings, StoredAppendix
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.series import bible as series_bible
from tests.helpers import series as series_helpers
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, rows

series = series_helpers.series
OTHER = "Mara Lindqvist"
TEXT = "Ein Fischer."


@pytest.fixture
def volume(series, project):
    """A volume whose own entry Jon has a text, an exclusion and an answered question, and
    whose other entry has a text and a question too: slug, ID of Jon, ID of the other."""
    slug = project["slug"]
    write_book(slug, ["Jon wartet."], approve=False)
    other = bible.list_entities(slug)[0].id
    data = EntityCreate(type="character", name="Jon", description="Der Mörder.", first_chapter=1)
    jon = bible.create_entity(slug, data).id
    texts = {jon: TEXT, other: "Wärterin."}
    stored = StoredAppendix(
        settings=AppendixSettings(characters=True), texts=texts, excluded=[jon], previously="Davor."
    )
    appendix.store.save(slug, stored)
    questions = [{"chapter": 1, "question": "?", "answer": "Ja.", "target": "bible"}] * 2
    ids = [{"entity_id": jon}, {"entity_id": other}]
    add_rows(slug, "chapter_questions", *(q | i for q, i in zip(questions, ids, strict=True)))
    return slug, jon, other


def _check(slug: str, jon: int, other: int) -> None:
    stored = appendix.store.load(slug)
    assert stored.texts == {jon: TEXT, other: "Wärterin."}
    assert stored.excluded == [jon]
    assert stored.settings.characters and stored.previously == "Davor."
    found = rows(slug, "SELECT entity_id FROM chapter_questions ORDER BY id")
    assert found == [(jon,), (other,)]


def _series_id(series: dict, name: str = "Jon") -> int:
    return next(-e.id for e in series_bible.list_entities(series["slug"]) if e.name == name)


def test_a_promoted_entry_keeps_its_appendix_text_and_question(client, series, volume):
    slug, jon, other = volume
    url = f"/api/series/{series['slug']}/volumes/{slug}/promote/{jon}"
    assert client.post(url).status_code == 200
    _check(slug, _series_id(series), other)
    chapters.mark_approved(slug, 1, "Zusammenfassung")
    entry = next(e for e in appendix.get_appendix(slug).entries if e.name == "Jon")
    assert (entry.text, entry.own_text, entry.include) == (TEXT, True, False)


def test_approving_the_chapter_keeps_them_too(client, claude, series, volume):
    slug, _, other = volume
    assert client.post(f"/api/projects/{slug}/chapters/1/check").status_code == 200
    response = client.post(f"/api/projects/{slug}/chapters/1/approve")
    assert response.status_code == 200, response.text
    _check(slug, _series_id(series), other)


def test_a_volume_that_leaves_its_series_keeps_them(client, series, volume):
    slug, jon, _ = volume
    client.post(f"/api/series/{series['slug']}/volumes/{slug}/promote")
    _check(slug, _series_id(series), _series_id(series, OTHER))
    assert client.delete(f"/api/series/{series['slug']}/volumes/{slug}").status_code == 204
    own = {e.name: e.id for e in bible.list_entities(slug)}
    _check(slug, own["Jon"], own[OTHER])


def test_promotion_without_appendix_writes_no_file(series, project):
    slug = project["slug"]
    series_bible.promote(series["slug"], slug, bible.list_entities(slug)[0].id)
    assert not appendix.store.path(slug).exists()
