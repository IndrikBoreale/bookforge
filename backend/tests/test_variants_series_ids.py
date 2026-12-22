"""A plot variant (M31) moved to a computer whose copy of the series has other entry IDs
(#370): its data stays with the series entries it was recorded for."""

import io
import json
import shutil
import zipfile

import pytest

from app import jsonfile
from app.appendix import service as appendix
from app.backup import series_ids
from app.backup.layout import PREFIX, SERIES_ENTRIES
from app.bible import store as bible
from app.projects import store as projects
from app.series import bible as series_bible
from app.series import store as series_store
from app.series.models import OverrideInput, SeriesEntityUpdate
from app.variants import restore as variant_restore
from tests.helpers import series_ids as helpers
from tests.helpers.backup import _export, _rewrite
from tests.helpers.series import write_book
from tests.helpers.series_ids import (
    OTHER_IDS,
    PLACES,
    SERIES,
    add_data,
    friends,
    import_archive,
    make_series,
    places,
)
from tests.helpers.variants import add_rows, rows, series_dump

new_device = helpers.new_device
other_device = helpers.other_device

QUESTIONS = "SELECT entity_id FROM chapter_questions ORDER BY id"


@pytest.fixture
def pair(client, project):
    """Volume 1 with data for its series entries, and a variant from chapter 2 on."""
    slug = project["slug"]
    ids = make_series(client, slug)
    write_book(slug, ["Eins."])
    add_data(slug, ids)
    question = {"chapter": 1, "question": "Wo?", "target": "bible", "entity_id": ids["Mara"]}
    add_rows(slug, "chapter_questions", question)
    data = {"title": "Mara flieht", "branch_from": 2}
    return slug, client.post(f"/api/projects/{slug}/variants", json=data).json()["slug"]


@pytest.fixture
def archives(client, pair):
    return [_export(client, slug) for slug in pair]


def is_right(variant: str, ids: dict[str, int]) -> bool:
    stored = appendix.store.load(variant)
    assert places(variant) == PLACES
    assert friends(variant) == [{"Mara", "Jonas"}]
    assert stored.texts == {ids["Runa"]: "Eine Fischerin."}
    assert stored.excluded == [ids["Jonas"]]
    assert rows(variant, QUESTIONS) == [(ids["Mara"],)]
    return not is_waiting(variant)


def is_waiting(variant: str) -> bool:
    return (projects.project_dir(variant) / SERIES_ENTRIES).is_file()


def raw(variant: str) -> list:
    tables = ("entity_states", "relations", "chapter_questions", "entities")
    found = [rows(variant, f"SELECT * FROM {t} ORDER BY id") for t in tables]
    return [*found, appendix.store.load(variant)]


@pytest.mark.parametrize("local", OTHER_IDS)
def test_variant_after_its_original(client, pair, archives, other_device, local):
    original, variant = pair
    ids = other_device(*local)
    assert import_archive(client, archives[0]) == []
    before = series_dump(SERIES)
    assert import_archive(client, archives[1]) == []
    assert is_right(variant, ids)
    # Again, and as a second variant: the IDs of the archive are mapped anew each time
    assert import_archive(client, archives[1], replace=True) == []
    assert import_archive(client, archives[1], slug="zweite") == []
    assert is_right(variant, ids) and is_right("zweite", ids)
    assert client.get(f"/api/projects/{variant}/bible").json() == []
    assert series_dump(SERIES) == before
    assert series_store.get_series(SERIES).volumes == [original]
    # What is exported from here has the IDs used here
    assert import_archive(client, _export(client, variant), replace=True) == []
    assert is_right(variant, ids)


@pytest.mark.parametrize("local", OTHER_IDS)
def test_variant_before_its_original(client, pair, archives, other_device, local):
    original, variant = pair
    ids = other_device(*local)
    before = series_dump(SERIES)
    (notice,) = import_archive(client, archives[1])
    assert notice["code"] == "backup.variant_original_missing"
    assert is_waiting(variant)
    # An unrelated import changes nothing, and a backup made meanwhile waits as well
    waiting = _export(client, variant)
    client.post("/api/projects", json={"title": "Anderes", "genre": "fantasy"})
    import_archive(client, _export(client, "anderes"), replace=True)
    assert is_waiting(variant)

    assert import_archive(client, archives[0]) == []
    assert is_right(variant, ids) and places(original) == PLACES
    assert import_archive(client, waiting, replace=True) == []
    assert is_right(variant, ids)
    assert series_dump(SERIES) == before


def test_series_comes_with_the_original(client, pair, archives, new_device):
    variant = pair[1]
    new_device()
    import_archive(client, archives[1])
    assert is_waiting(variant)
    assert import_archive(client, archives[0]) == []
    assert is_right(variant, {"Mara": -1, "Jonas": -2, "Runa": -3})


def test_series_that_lists_the_missing_original(client, pair, archives, other_device):
    """Another volume brought the series along; the variant already reads it."""
    original, variant = pair
    ids = other_device("Jonas", "Runa", "Mara")
    series = series_store.get_series(SERIES)
    series_store._write(series.model_copy(update={"volumes": [original]}))
    (notice,) = import_archive(client, archives[1])
    assert notice["code"] == "backup.variant_original_missing"
    assert is_right(variant, ids)


def test_series_arrives_with_another_volume(client, pair, new_device):
    """Not the original, but another volume of its series is imported after the variant."""
    variant = pair[1]
    data = {"title": "Zweiter Band"}
    second = client.post(f"/api/series/{SERIES}/volumes/next", json=data).json()["slug"]
    archives = [_export(client, slug) for slug in (variant, second)]
    new_device()
    import_archive(client, archives[0])
    import_archive(client, archives[1])
    assert is_right(variant, {"Mara": -1, "Jonas": -2, "Runa": -3})


@pytest.mark.parametrize("variant_first", [False, True])
def test_entry_missing_here_moves_into_the_variant(client, pair, other_device, variant_first):
    original, variant = pair
    override = OverrideInput(description="Inzwischen Kapitänin.")
    series_bible.set_override(SERIES, 1, original, override)
    archives = [_export(client, slug) for slug in pair]
    ids = other_device("Runa", "Jonas")
    before = series_dump(SERIES)
    notices = []
    for data in reversed(archives) if variant_first else archives:
        notices += import_archive(client, data)
    assert {
        "code": "backup.variant_entries_copied",
        "params": {"series": "Küstensaga", "variant": "Mara flieht", "names": "Mara"},
    } in notices
    (mara,) = bible.list_entities(variant)
    assert (mara.name, mara.description) == ("Mara", "Inzwischen Kapitänin.")
    assert is_right(variant, {**ids, "Mara": mara.id})
    # A new row of the variant, so no other version of the book has its ID
    assert mara.id not in {e.id for e in bible.list_entities(original)}
    assert series_dump(SERIES) == before


def test_entry_hidden_from_the_variant_is_no_match(client, pair, archives, other_device):
    """Here the original promoted its Mara after the branch, which the variant does not see."""
    original, variant = pair
    ids = other_device("Runa", "Jonas")
    import_archive(client, archives[0])
    mara = next(e for e in bible.list_entities(original) if e.name == "Mara")
    series_bible.promote(SERIES, original, mara.id)
    (notice,) = import_archive(client, archives[1])
    assert notice["params"]["names"] == "Mara"
    (own,) = bible.list_entities(variant)
    assert is_right(variant, {**ids, "Mara": own.id})


def test_original_without_a_series_here(client, pair, archives, new_device):
    """It can never join one while it has variants, so the variant keeps its entries."""
    original, variant = pair
    new_device()
    client.post("/api/projects", json={"title": "O", "slug": original, "genre": "fantasy"})
    (notice,) = import_archive(client, archives[1])
    assert notice["params"]["names"] == "Jonas, Mara, Runa"
    assert is_right(variant, {e.name: e.id for e in bible.list_entities(variant)})


def test_same_computer_changes_nothing(client, pair, archives):
    original, variant = pair
    series_bible.update_entity(SERIES, 1, SeriesEntityUpdate(name="Mara Berg"))
    before, dump = raw(variant), series_dump(SERIES)
    assert import_archive(client, archives[1], replace=True) == []
    assert import_archive(client, archives[0], replace=True) == []
    assert raw(variant) == before and series_dump(SERIES) == dump
    assert not is_waiting(variant)


def without_entries(data: bytes) -> bytes:
    """The archive as it was written before #370."""

    def change(name, content):
        if name.endswith(SERIES_ENTRIES):
            return None
        if name == "manifest.json":
            manifest = json.loads(content)
            manifest["files"] = [f for f in manifest["files"] if f["path"] != SERIES_ENTRIES]
            content = json.dumps(manifest)
        return name, content

    return _rewrite(data, change)


@pytest.mark.parametrize("variant_first", [False, True])
def test_older_archive_still_restores(client, pair, archives, variant_first):
    """Without the entries nothing is guessed: the IDs stay as they are."""
    original, variant = pair
    before = raw(variant)
    old = without_entries(archives[1])
    with zipfile.ZipFile(io.BytesIO(old)) as zf:
        assert PREFIX + SERIES_ENTRIES not in zf.namelist()
    if variant_first:
        for slug in pair:
            shutil.rmtree(projects.project_dir(slug))
        import_archive(client, old)
        assert import_archive(client, archives[0], replace=False) == []
    else:
        assert import_archive(client, old, replace=True) == []
    assert raw(variant) == before


def test_failed_mapping_is_done_with_the_next_import(
    client, pair, archives, other_device, monkeypatch
):
    original, variant = pair
    ids = other_device("Jonas", "Mara", "Runa")
    import_archive(client, archives[1])
    before = raw(variant)
    series = series_store.get_series(SERIES)
    series_store._write(series.model_copy(update={"volumes": [original]}))
    write = jsonfile.write_model

    def fail(path, model):
        if path.name == series_ids.APPENDIX_FILE:
            raise OSError
        write(path, model)

    with monkeypatch.context() as patch:
        patch.setattr(jsonfile, "write_model", fail)
        with pytest.raises(OSError):
            variant_restore.map_waiting()
    assert raw(variant) == before and is_waiting(variant)
    import_archive(client, archives[0])
    assert is_right(variant, ids)


def test_a_volume_archives_no_entry_list(client, pair, archives):
    names = {
        f["path"]
        for f in client.post(
            "/api/backup/inspect", files={"file": ("a.zip", archives[0], "application/zip")}
        ).json()["manifest"]["files"]
    }
    assert SERIES_ENTRIES not in names
