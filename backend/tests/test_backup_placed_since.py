"""What became of an unfinished import of a volume (`app.backup.placed`) when the author has gone on
since, when it replaced a project, or when its note could not go."""

import contextlib
import shutil
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import swap
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.projects import store as projects
from app.projects.db import connect as projects_connect
from app.series import removal
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers import placing, series_delete, series_order
from tests.helpers.backup import _export, _upload
from tests.helpers.files import ALWAYS, Moves, record_pauses
from tests.helpers.placing import (
    PLACE,
    book,
    bring_back,
    run_until,
    staging_is_clean,
)
from tests.helpers.series_delete import staging, take_away
from tests.helpers.series_order import entry, views
from tests.helpers.variants import add_rows, rows

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three
trilogy = series_order.trilogy
gone = placing.gone


@pytest.mark.parametrize("since", ["written", "made anew"])
def test_a_book_the_author_worked_in_since_stays(client, gone, since, monkeypatch, caplog):
    """The start could not move it away, so it was there like any other book."""
    _series, slug, file, _before = gone
    run_until(file, (*PLACE, 1, "after"))
    with monkeypatch.context() as patch:
        Moves(patch, failing=ALWAYS)
        swap.recover()
    assert projects.stored(slug) and "could not be finished" in caplog.text
    if since == "written":
        (projects.project_dir(slug) / "script").mkdir(exist_ok=True)
        jsonfile.write_text(projects.project_dir(slug) / "script" / "neu.md", "Geschrieben")
    else:
        shutil.rmtree(projects.project_dir(slug))
        data = {"title": "Neu", "slug": slug, "genre": "fantasy"}
        assert client.post("/api/projects", json=data).status_code == 201
    now = book(slug)
    swap.recover()
    assert book(slug) == now and staging_is_clean()


@pytest.fixture
def note_stays(monkeypatch):
    """Meanwhile another program has the note of the import open."""

    @contextlib.contextmanager
    def locked():
        real = Path.unlink

        def unlink(path, *args, **kwargs):
            if path.name.startswith(("placed-", "arrived-")):
                raise PermissionError(13, "in use")
            return real(path, *args, **kwargs)

        with monkeypatch.context() as patch:
            record_pauses(patch)
            patch.setattr(Path, "unlink", unlink)
            yield
        assert [name for name in staging() if name.startswith(("placed-", "arrived-"))]

    return locked


@pytest.mark.parametrize("then", ["volume", "series"])
def test_a_note_that_could_not_go_takes_no_book_away(client, gone, then, note_stays):
    """Later the author takes the book out of its series."""
    series, slug, file, _before = gone
    with note_stays():
        bring_back(client, file.read_bytes())
    path = f"/api/series/{series}" + (f"/volumes/{slug}" if then == "volume" else "")
    assert client.delete(path).status_code == 204
    now = book(slug)
    swap.recover()
    assert book(slug) == now and staging_is_clean()


@pytest.mark.parametrize("replace", [False, True])
@pytest.mark.parametrize("when", ["before", "after"])
def test_a_stop_before_the_names_of_the_translation_are_back(
    client, trilogy, tmp_path, replace, when
):
    """The volume has arrived; what comes after that is done at the next start."""
    series, _first, second, _third = trilogy
    translation = client.post(f"/api/projects/{second}/translations").json()["slug"]
    mara = -entry(series, "Mara Lindqvist").id
    row = {"source_id": mara, "type": "character", "source_name": "Mara", "name": "Mary"}
    add_rows(translation, "glossary", {**row, "status": "confirmed"})
    file = tmp_path / "band.zip"
    file.write_bytes(_export(client, second))
    before = views(series), book(second)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    if not replace:
        # The glossary only knows the name the entry had
        with projects_connect(translation) as conn:
            conn.execute("UPDATE glossary SET source_name = 'Mara Lindqvist'")
        shutil.rmtree(take_away(second))
    run_until(file, ("app.backup.glossary_ids", "map_waiting", 1, when), replace=replace)
    assert rows(translation, "SELECT source_id FROM glossary") != [(mara,)]
    swap.recover()
    assert rows(translation, "SELECT source_id, name FROM glossary") == [(mara, "Mary")]
    assert (views(series), book(second)) == before and staging_is_clean()


def test_a_note_that_could_not_go_does_not_undo_a_removal(client, gone, note_stays, monkeypatch):
    """BookForge is stopped while the author removes the volume again: that is newer."""
    series, slug, file, _before = gone
    with note_stays():
        bring_back(client, file.read_bytes())

    class Stopped(BaseException):
        pass

    def stop(*args) -> None:
        raise Stopped

    with monkeypatch.context() as patch:
        patch.setattr(removal, "_leave", stop)
        with pytest.raises(Stopped):
            removal.remove_volume(series, slug)
    swap.recover()
    assert slug not in series_store.get_series(series).volumes
    assert projects.stored(slug) and staging_is_clean()


def test_a_note_that_could_not_go_moves_no_newer_name(client, trilogy, tmp_path, note_stays):
    """What the numbers meant before the import says nothing about entries made since."""
    series, _first, second, _third = trilogy
    translation = client.post(f"/api/projects/{second}/translations").json()["slug"]
    data = _export(client, second)
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    copies = {e.id for e in bible.list_entities(second)}
    with note_stays():
        response = _upload(client, "/api/backup/import", data, replace=True)
    assert response.status_code == 201, response.text
    new = bible.create_entity(second, EntityCreate(type="place", name="Klippe")).id
    assert new in copies
    row = {"source_id": new, "type": "place", "source_name": "Klippe", "name": "Cliff"}
    add_rows(translation, "glossary", {**row, "status": "confirmed"})
    swap.recover()
    assert rows(translation, "SELECT source_id FROM glossary") == [(new,)]
    assert staging_is_clean()


@pytest.mark.parametrize("starts", [1, 2])
def test_an_old_book_that_came_back_is_not_taken_away(
    client, trilogy, tmp_path, starts, monkeypatch
):
    """Its replacement failed and it could not come back; then the second try was stopped."""
    series, _first, second, _third = trilogy
    file = tmp_path / "band.zip"
    file.write_bytes(_export(client, second))
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    now = views(series), book(second)
    with monkeypatch.context() as patch:
        Moves(patch, failing=range(2, 1000))
        response = _upload(client, "/api/backup/import", file.read_bytes(), replace=True)
    assert response.json()["detail"]["code"] == "backup.not_put_back"
    run_until(file, (*PLACE, 1, "after"))
    if starts == 2:  # The first one is stopped, too
        real = swap.place

        class Stopped(BaseException):
            pass

        def stop(*args, **kwargs) -> None:
            real(*args, **kwargs)
            raise Stopped

        with monkeypatch.context() as patch:
            patch.setattr(swap, "place", stop)
            with pytest.raises(Stopped):
                swap.recover()
    swap.recover()
    assert (views(series), book(second)) == now


def test_a_replacement_taken_back_leaves_the_old_book_alone(client, trilogy, tmp_path):
    """It was no volume, and it is in its place again."""
    series, _first, second, _third = trilogy
    file = tmp_path / "band.zip"
    file.write_bytes(_export(client, second))
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    now = views(series), book(second)
    run_until(file, ("app.backup.swap", "_finish", 1, "before"), replace=True)
    swap.recover()
    assert (views(series), book(second)) == now
    swap.recover()
    assert (views(series), book(second)) == now
    assert not [name for name in staging() if name.endswith(swap.RUNNING)]
