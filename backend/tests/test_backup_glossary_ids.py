"""Restoring the translation of a volume where the series has other entry IDs (#362): every
glossary row stays with the series entry it was made for."""

import json
import shutil

import pytest

from app.backup import glossary_ids
from app.backup.layout import SERIES_ENTRIES
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import glossary as series_glossary
from app.series.models import SeriesEntityUpdate
from app.translation import glossary
from tests.helpers import series_ids as helpers
from tests.helpers.backup import _export, _rewrite
from tests.helpers.series_ids import (
    OTHER_IDS,
    PLACES,
    SERIES,
    add_data,
    import_archive,
    make_series,
)
from tests.helpers.variants import add_rows, series_dump

new_device = helpers.new_device
other_device = helpers.other_device

ENGLISH = {"Mara": "Mary", "Jonas": "Jonah", "Runa": "Rune"}


def without_entries(data: bytes) -> bytes:
    """The archive as it was written before #362."""

    def change(name, content):
        if name.endswith(SERIES_ENTRIES):
            return None
        if name == "manifest.json":
            manifest = json.loads(content)
            manifest["files"] = [f for f in manifest["files"] if f["path"] != SERIES_ENTRIES]
            content = json.dumps(manifest)
        return name, content

    return _rewrite(data, change)


@pytest.fixture
def pair(client, project):
    """Volume 1 and its translation with a name for each series entry and an own entry."""
    slug = project["slug"]
    ids = make_series(client, slug)
    chapters.create_chapter(slug, ChapterCreate(title="Eins"))
    own = bible.create_entity(slug, EntityCreate(type="place", name="Hafen")).id
    response = client.post(f"/api/projects/{slug}/translations", json={})
    assert response.status_code == 201, response.text
    translation = response.json()["slug"]
    items = [(ids[n], "character", n, ENGLISH[n]) for n in PLACES]
    for source_id, kind, source, name in [*items, (own, "place", "Hafen", "Harbour")]:
        row = {"source_id": source_id, "type": kind, "source_name": source, "name": name}
        add_rows(translation, "glossary", {**row, "status": "confirmed"})
    return slug, translation


@pytest.fixture(params=["new", "old"])
def archives(client, pair, request):
    """Original, translation; the latter also as written before #362."""
    original, translation = (_export(client, slug) for slug in pair)
    return original, translation if request.param == "new" else without_entries(translation)


def rows(translation: str) -> dict[str, tuple[int, str]]:
    return {e.source_name: (e.source_id, e.name) for e in glossary.list_glossary(translation)}


def is_right(translation: str, ids: dict[str, int]) -> bool:
    found = rows(translation)
    assert found.pop("Hafen")[1] == "Harbour"
    assert found == {name: (ids[name], ENGLISH[name]) for name in PLACES}
    return not is_waiting(translation)


def is_waiting(translation: str) -> bool:
    return (projects.project_dir(translation) / SERIES_ENTRIES).is_file()


def confirm(client, translation: str, source_id: int) -> None:
    url = f"/api/projects/{translation}/translation/glossary/{source_id}"
    response = client.patch(url, json={"status": "confirmed"})
    assert response.status_code == 200, response.text


def shared(original: str) -> dict[int, str]:
    return {i: e["name"] for i, e in series_glossary.shared_entries(original).items()}


@pytest.mark.parametrize("translation_first", [False, True])
@pytest.mark.parametrize("local", OTHER_IDS)
def test_rows_stay_with_their_entries(
    client, pair, archives, other_device, local, translation_first
):
    original, translation = pair
    ids = other_device(*local)
    before = series_dump(SERIES)
    if translation_first:
        (notice,) = import_archive(client, archives[1])
        assert notice["code"] == "backup.translation_source_missing"
        assert is_waiting(translation)
        assert import_archive(client, archives[0]) == []
    else:
        assert import_archive(client, archives[0]) == []
        assert import_archive(client, archives[1]) == []
    assert is_right(translation, ids)
    assert series_dump(SERIES) == before
    # What is exported here has the IDs used here
    assert import_archive(client, _export(client, translation), replace=True) == []
    assert is_right(translation, ids)

    confirm(client, translation, ids["Mara"])
    assert shared(original) == {ids["Mara"]: "Mary"}


def test_backup_of_a_waiting_translation_waits_too(client, pair, archives, other_device):
    ids = other_device("Jonas", "Runa", "Mara")
    import_archive(client, archives[1])
    waiting = _export(client, pair[1])
    import_archive(client, archives[0])
    assert import_archive(client, waiting, replace=True) == []
    assert is_right(pair[1], ids)


def test_missing_entry_is_found_in_the_bible_of_the_original(client, pair, archives, other_device):
    """The original has data for all three, so its import copies the missing Mara."""
    original, translation = pair
    add_data(original, {"Mara": -1, "Jonas": -2, "Runa": -3})
    data = _export(client, original)
    ids = other_device("Tarek", "Runa", "Jonas")
    import_archive(client, data)
    import_archive(client, archives[1])
    mara = next(e.id for e in bible.list_entities(original) if e.name == "Mara")
    assert is_right(translation, {**ids, "Mara": mara})


def test_row_without_an_entry_belongs_to_nobody(client, pair, archives, other_device):
    """Its name is kept for the translation, but no entry of the series gets it."""
    original, translation = pair
    ids = other_device("Tarek", "Jonas", "Runa")
    import_archive(client, archives[0])
    import_archive(client, archives[1])
    source_id, name = rows(translation)["Mara"]
    assert name == "Mary" and source_id < 0 and source_id not in ids.values()
    confirm(client, translation, source_id)
    assert shared(original) == {}
    # It finds its entry as soon as there is one
    mara = -helpers.add_entry("Mara")
    import_archive(client, _export(client, translation), replace=True)
    assert is_right(translation, {**ids, "Mara": mara})


def test_same_computer_keeps_rows_of_renamed_entries(client, pair):
    translation = pair[1]
    series_bible.update_entity(SERIES, 1, SeriesEntityUpdate(name="Mara Berg"))
    data = _export(client, translation)
    before = rows(translation)
    series_bible.update_entity(SERIES, 2, SeriesEntityUpdate(name="Mara"))
    assert import_archive(client, data, replace=True) == []
    assert rows(translation) == before


def test_book_without_series_names_adds_no_file(client, project):
    slug = project["slug"]
    translation = client.post(f"/api/projects/{slug}/translations", json={}).json()["slug"]
    data = _export(client, translation)
    shutil.rmtree(projects.project_dir(slug))
    import_archive(client, data, replace=True)
    assert not is_waiting(translation)


def test_joining_a_series_ends_the_waiting(client, pair, archives, new_device):
    """Rows made from then on have the IDs used here and must not be mapped again."""
    original, translation = pair
    new_device()
    import_archive(client, archives[1])
    client.post("/api/projects", json={"title": "O", "slug": original, "genre": "fantasy"})
    client.post("/api/series", json={"title": "X", "from_project": original})
    assert not is_waiting(translation)


def test_failed_mapping_is_done_later(client, pair, archives, other_device, monkeypatch):
    original, translation = pair
    ids = other_device("Jonas", "Mara", "Runa")
    import_archive(client, archives[1])
    before = rows(translation)
    client.post("/api/projects", json={"title": "O", "slug": original, "genre": "fantasy"})
    with monkeypatch.context() as patch:

        def fail(*_):
            raise OSError

        patch.setattr(glossary_ids, "_rewrite", fail)
        with pytest.raises(OSError):
            glossary_ids.map_waiting()
    assert rows(translation) == before and is_waiting(translation)
    import_archive(client, archives[0], replace=True, other_book=True)
    assert is_right(translation, ids)
