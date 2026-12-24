"""A volume imported under another name is a standalone book (#363): it keeps the series
entries it could see, and its data stays with them."""

import pytest

from app.appendix import service as appendix
from app.bible import store as bible
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.series import bible as series_bible
from app.series.models import OverrideInput
from tests.helpers import series_ids as helpers
from tests.helpers.backup import _export
from tests.helpers.series_ids import (
    PLACES,
    SERIES,
    add_data,
    add_entry,
    friends,
    import_archive,
    make_series,
    places,
)
from tests.helpers.variants import add_rows, dump, rows, series_dump

new_device = helpers.new_device
other_device = helpers.other_device

NOTICE = {"code": "backup.series_not_joined", "params": {"series": "Küstensaga"}}


@pytest.fixture
def volume(client, project):
    slug = project["slug"]
    ids = make_series(client, slug)
    chapters.create_chapter(slug, ChapterCreate(title="Eins"))
    add_data(slug, ids)
    question = {"chapter": 1, "question": "Wo?", "target": "bible", "entity_id": ids["Mara"]}
    add_rows(slug, "chapter_questions", question)
    return slug


def is_right(copy: str) -> bool:
    own = {e.name: e.id for e in bible.list_entities(copy)}
    assert places(copy) == PLACES
    assert friends(copy) == [{"Mara", "Jonas"}]
    stored = appendix.store.load(copy)
    assert stored.texts == {own["Runa"]: "Eine Fischerin."}
    assert stored.excluded == [own["Jonas"]]
    assert rows(copy, "SELECT entity_id FROM chapter_questions") == [(own["Mara"],)]
    return True


@pytest.mark.parametrize("elsewhere", [False, True])
def test_copy_keeps_the_entries_and_their_data(client, volume, new_device, elsewhere):
    add_entry("Tarek", description="Ohne Daten.", first_chapter=1)
    add_entry("Ilse", first_volume=2)
    override = OverrideInput(description="Inzwischen Kapitänin.")
    series_bible.set_override(SERIES, 1, volume, override)
    data = _export(client, volume)
    before = dump(volume), series_dump(SERIES)
    if elsewhere:
        new_device()
    assert import_archive(client, data, slug="kopie") == [NOTICE]
    assert is_right("kopie")
    own = {e.name: e.description for e in bible.list_entities("kopie")}
    # As the volume saw them; Ilse appears in volume 2 only
    assert set(own) == {*PLACES, "Tarek"}
    assert own["Mara"] == "Inzwischen Kapitänin." and own["Tarek"] == "Ohne Daten."
    if not elsewhere:
        assert (dump(volume), series_dump(SERIES)) == before


def test_data_survives_joining_another_series(client, volume):
    import_archive(client, _export(client, volume), slug="kopie")
    created = client.post("/api/series", json={"title": "Neu", "from_project": "kopie"})
    assert created.status_code == 201, created.text
    assert is_right("kopie")


def test_own_entry_of_the_same_name(client, volume):
    """Without data the series entry is left out, as when a volume leaves its series; with
    data it gets a number, so nothing is lost."""
    add_entry("Tarek")
    own = [{"type": "character", "name": name} for name in ("Mara", "Tarek")]
    add_rows(volume, "entities", *own)
    import_archive(client, _export(client, volume), slug="kopie")
    names = sorted(e.name for e in bible.list_entities("kopie"))
    assert names == ["Jonas", "Mara", "Mara (2)", "Runa", "Tarek"]
    assert places("kopie")["Mara (2)"] == "Leuchtturm"


def test_replacing_a_volume_uses_the_entries_of_its_series(client, volume, other_device):
    """The replaced book stays a volume here, so it gets no second copy of what it sees."""
    data = _export(client, volume)
    ids = other_device("Jonas", "Runa", "Mara")
    second = client.post(f"/api/series/{SERIES}/volumes/next", json={"title": "Zwei"}).json()
    import_archive(client, data, slug=second["slug"], replace=True, other_book=True)
    assert bible.list_entities(second["slug"]) == []
    assert places(second["slug"]) == PLACES
    assert appendix.store.load(second["slug"]).excluded == [ids["Jonas"]]
