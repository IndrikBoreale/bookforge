"""Restoring a volume into a series that already exists here with other entry IDs (#358):
everything stored for a series entry stays with that entry."""

import sqlite3

import pytest

from app.appendix import service as appendix
from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.projects.db import connect
from app.series import bible as series_bible
from app.series.models import OverrideInput, SeriesEntityUpdate
from app.timeline import store as timeline
from tests.helpers import series_ids as helpers
from tests.helpers.backup import _export, _replace_file
from tests.helpers.series_ids import (
    OTHER_IDS,
    PLACES,
    SERIES,
    add_data,
    add_entry,
    friends,
    import_archive,
    make_series,
    places,
)

new_device = helpers.new_device
other_device = helpers.other_device


@pytest.fixture
def archive(client, project):
    """A volume with data for series entries (see the helpers). Slug, archive."""
    slug = project["slug"]
    ids = make_series(client, slug)
    chapters.create_chapter(slug, ChapterCreate(title="Eins"))
    add_data(slug, ids)
    return slug, _export(client, slug)


@pytest.mark.parametrize("local", OTHER_IDS)
def test_data_stays_with_its_series_entry(client, archive, other_device, local):
    slug, data = archive
    ids = other_device(*local)
    assert import_archive(client, data) == []
    for _ in range(2):
        assert places(slug) == PLACES
        assert friends(slug) == [{"Mara", "Jonas"}]
        stored = appendix.store.load(slug)
        assert stored.texts == {ids["Runa"]: "Eine Fischerin."}
        assert stored.excluded == [ids["Jonas"]]
        assert client.get(f"/api/projects/{slug}/bible").json() == []
        # Second round: the volume is already listed in the local series
        assert client.get(f"/api/series/{SERIES}").json()["volumes"] == [slug]
        assert import_archive(client, data, replace=True) == []


def test_entry_missing_here_moves_into_the_volume(client, archive, other_device):
    slug, data = archive
    other_device("Tarek", "Jonas")
    assert import_archive(client, data) == [
        {
            "code": "backup.series_entries_copied",
            "params": {"series": "Küstensaga", "names": "Mara, Runa"},
        }
    ]
    assert places(slug) == PLACES
    assert friends(slug) == [{"Mara", "Jonas"}]
    own = {e["name"]: e for e in client.get(f"/api/projects/{slug}/bible").json()}
    assert set(own) == {"Mara", "Runa"}
    assert own["Mara"]["description"] == "Mara von Band 1."
    assert appendix.store.load(slug).texts == {own["Runa"]["id"]: "Eine Fischerin."}
    assert [e.name for e in series_bible.list_entities(SERIES)] == ["Jonas", "Tarek"]


def test_copied_entry_is_as_the_volume_saw_it(client, archive, other_device):
    slug, _ = archive
    override = OverrideInput(description="Inzwischen Kapitänin.")
    series_bible.set_override(SERIES, 1, slug, override)
    data = _export(client, slug)
    other_device("Jonas", "Runa")
    import_archive(client, data)
    (mara,) = client.get(f"/api/projects/{slug}/bible").json()
    assert (mara["name"], mara["description"]) == ("Mara", "Inzwischen Kapitänin.")


def test_copied_entry_avoids_names_taken_here(client, archive, other_device):
    """ "Mara" is only an alias of somebody else here: never the same character."""
    slug, _ = archive
    series_bible.update_entity(SERIES, 1, SeriesEntityUpdate(aliases=["Wärterin", "Kapitänin"]))
    data = _export(client, slug)
    other_device("Jonas", "Runa")
    add_entry("Mara Berg", aliases=["Mara", "Kapitänin"])
    (notice,) = import_archive(client, data)
    assert notice["params"]["names"] == "Mara (2)"
    assert places(slug) == {"Mara (2)": "Leuchtturm", "Jonas": "Hafen", "Runa": "Insel"}
    (mara,) = client.get(f"/api/projects/{slug}/bible").json()
    assert mara["aliases"] == ["Wärterin"]


def test_same_computer_keeps_ids_of_renamed_entries(client, archive):
    slug, data = archive
    series_bible.update_entity(SERIES, 1, SeriesEntityUpdate(name="Mara Berg"))
    before = [s.entity_id for s in timeline.list_states(slug)]
    assert import_archive(client, data, replace=True) == []
    assert [s.entity_id for s in timeline.list_states(slug)] == before == [-1, -2, -3]
    assert places(slug) == {"Mara Berg": "Leuchtturm", "Jonas": "Hafen", "Runa": "Insel"}
    assert client.get(f"/api/projects/{slug}/bible").json() == []


def test_entry_deleted_here_since_the_backup_comes_back(client, archive):
    slug, data = archive
    series_bible.delete_entity(SERIES, 1)
    assert places(slug) == {"Jonas": "Hafen", "Runa": "Insel"}
    (notice,) = import_archive(client, data, replace=True)
    assert notice["params"]["names"] == "Mara"
    assert places(slug) == PLACES


def test_leftovers_of_a_deleted_entry_reach_nobody(client, archive, other_device):
    """The entry was already gone when the backup was made; its ID is Tarek's here."""
    slug, _ = archive
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO chapter_questions (chapter, question, target, entity_id, created_at)"
            " VALUES (1, 'Wo?', 'bible', -1, ''), (1, 'Wer?', 'bible', -2, '')"
        )
    series_bible.delete_entity(SERIES, 1)
    data = _export(client, slug)
    ids = other_device("Tarek", "Runa", "Jonas")
    assert import_archive(client, data) == []
    assert places(slug) == {"Jonas": "Hafen", "Runa": "Insel"}
    assert friends(slug) == []
    with connect(slug) as conn:
        rows = conn.execute("SELECT entity_id FROM chapter_questions ORDER BY id").fetchall()
    assert [r["entity_id"] for r in rows] == [None, ids["Jonas"]]


def test_archived_series_db_of_an_older_version(client, archive, other_device, tmp_path):
    slug, data = archive

    def old(content):
        path = tmp_path / "old.db"
        path.write_bytes(content)
        conn = sqlite3.connect(path)
        conn.execute("ALTER TABLE entities DROP COLUMN voice")
        conn.execute("DELETE FROM schema_migrations WHERE name LIKE '%voice%'")
        conn.commit()
        conn.close()
        return path.read_bytes()

    data = _replace_file(data, "series.db", old)
    other_device("Jonas", "Mara")
    import_archive(client, data)
    assert places(slug) == PLACES
