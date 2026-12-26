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
from app.projects.db import connect as projects_connect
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


# --- The original is imported, the translation is here (#498) ----------------------


def leave(client, slug: str) -> None:
    assert client.delete(f"/api/series/{SERIES}/volumes/{slug}").status_code == 204


def test_names_come_back_to_the_series_with_the_volume(client, pair):
    """Away from the series they belonged to the copies the volume had got."""
    original, translation = pair
    for source_id in (-1, -2, -3):
        confirm(client, translation, source_id)
    before, names = rows(translation), shared(original)
    data = _export(client, original)
    leave(client, original)
    assert min(source_id for source_id, _ in rows(translation).values()) > 0
    import_archive(client, data, replace=True)
    assert rows(translation) == before and shared(original) == names
    # A change reaches the other translations of the series again
    url = f"/api/projects/{translation}/translation/glossary/-1"
    assert client.patch(url, json={"name": "Marie"}).status_code == 200
    assert shared(original)[-1] == "Marie"


def test_a_renamed_entry_is_found_by_the_name_it_had_last(client, pair):
    """The glossary still says "Mara", which is another entry by now."""
    original, translation = pair
    data = _export(client, original)
    series_bible.update_entity(SERIES, 1, SeriesEntityUpdate(name="Mara Berg"))
    series_bible.update_entity(SERIES, 2, SeriesEntityUpdate(name="Mara"))
    before = rows(translation)
    leave(client, original)
    import_archive(client, data, replace=True)
    assert rows(translation) == before


def test_a_name_that_went_to_another_entry_is_no_match(client, pair):
    """Its own entry is deleted, and "Mara" was somebody else already."""
    original, translation = pair
    data = _export(client, original)
    series_bible.update_entity(SERIES, 1, SeriesEntityUpdate(name="Mara Berg"))
    series_bible.update_entity(SERIES, 2, SeriesEntityUpdate(name="Mara"))
    with projects_connect(translation) as conn:
        conn.execute("DELETE FROM glossary WHERE source_id = -2")
    leave(client, original)
    series_bible.delete_entity(SERIES, 1)
    lost = rows(translation)["Mara"]
    import_archive(client, data, replace=True)
    assert rows(translation)["Mara"] == lost and lost[0] > 0


def test_an_entry_of_the_archive_with_the_number_of_a_copy(client, pair):
    """The archive is from another computer, where the number went to something else."""
    original, translation = pair
    before = rows(translation)
    here = _export(client, original)
    for name in ("Klippe", "Bucht", "Watt"):
        bible.create_entity(original, EntityCreate(type="place", name=name))
    there = _export(client, original)
    import_archive(client, here, replace=True)
    leave(client, original)
    copies = {source_id for source_id, _ in rows(translation).values()}
    import_archive(client, there, replace=True)
    assert copies == {e.id for e in bible.list_entities(original)}
    assert rows(translation) == before


def test_an_entry_with_the_number_of_a_copy_without_the_old_project(client, pair):
    """The same, but nothing says any more what the copies were: the series has the names."""
    original, translation = pair
    before = rows(translation)
    here = _export(client, original)
    for name in ("Klippe", "Bucht", "Watt"):
        bible.create_entity(original, EntityCreate(type="place", name=name))
    there = _export(client, original)
    import_archive(client, here, replace=True)
    leave(client, original)
    shutil.rmtree(projects.project_dir(original))
    import_archive(client, there)
    assert rows(translation) == before


def test_a_name_confirmed_while_the_volume_was_away_reaches_the_series(client, pair):
    """One the series has already stays as it is there."""
    original, translation = pair
    confirm(client, translation, -2)
    data = _export(client, original)
    leave(client, original)
    for source, name in (("Mara", "Marie"), ("Jonas", "John")):
        url = f"/api/projects/{translation}/translation/glossary/{rows(translation)[source][0]}"
        client.patch(url, json={"name": name, "status": "confirmed"})
    assert shared(original) == {}
    import_archive(client, data, replace=True)
    assert shared(original) == {-1: "Marie", -2: "Jonah", -3: "Rune"}


def test_what_matches_nothing_stays(client, pair):
    original, translation = pair
    data = _export(client, original)
    late = bible.create_entity(original, EntityCreate(type="term", name="Weben")).id
    row = {"source_id": late, "type": "term", "source_name": "Weben", "name": "Weaving"}
    add_rows(translation, "glossary", {**row, "status": "confirmed"})
    before = rows(translation)
    leave(client, original)
    import_archive(client, data, replace=True)
    assert rows(translation) == before


def test_without_the_old_project_the_glossary_says_the_names(client, pair):
    original, translation = pair
    data, before = _export(client, original), rows(translation)
    leave(client, original)
    shutil.rmtree(projects.project_dir(original))
    import_archive(client, data)
    assert rows(translation) == before


def test_a_name_confirmed_again_meanwhile_is_kept(client, pair):
    """One row per entry: the one that belongs to it already stays."""
    original, translation = pair
    data = _export(client, original)
    leave(client, original)
    lost = rows(translation)["Jonas"][0]
    row = {"source_id": -2, "type": "character", "source_name": "Jonas", "name": "John"}
    add_rows(translation, "glossary", {**row, "status": "confirmed"})
    import_archive(client, data, replace=True)
    found = {e.source_id: e.name for e in glossary.list_glossary(translation)}
    assert (found[-2], found[lost], found[-1]) == ("John", "Jonah", "Mary")


def test_a_translation_that_cannot_be_changed_does_not_fail_the_import(
    client, pair, monkeypatch, caplog
):
    original, translation = pair
    data, before = _export(client, original), rows(translation)
    leave(client, original)

    def fail(*_):
        raise OSError("glossary locked")

    with monkeypatch.context() as patch:
        patch.setattr(glossary_ids, "_rewrite", fail)
        import_archive(client, data, replace=True)
    assert "glossary locked" in caplog.text
    import_archive(client, data, replace=True)  # Another import catches up
    assert rows(translation) == before
