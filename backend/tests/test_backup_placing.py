"""An import that replaces nothing and is not finished (#497): the book is a volume at its place
with all its data, or it is not there at all, and importing it again works."""

import contextlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import swap
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.config import get_settings
from app.projects import store as projects
from app.projects.db import connect as projects_connect
from app.series import removal
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers import series_delete, series_order
from tests.helpers.backup import _export, _upload
from tests.helpers.files import ALWAYS, Moves, lasting, record_pauses
from tests.helpers.series_delete import content, staging, take_away
from tests.helpers.series_order import entry, views
from tests.helpers.variants import add_rows, rows

saga = backup_helpers.saga
busy = series_delete.busy
three = series_delete.three
trilogy = series_order.trilogy
BACKEND = Path(__file__).resolve().parents[1]

# Imports the archive, and the process ends before or after the given call of a function
STOPPED = """
import os, sys
from importlib import import_module
from pathlib import Path
from app.backup import archive
file, replace, module, name, number, when = sys.argv[1:]
owner = import_module(module)
real, calls = getattr(owner, name), []
def stop(*args, **kwargs):
    calls.append(args)
    last = len(calls) == int(number)
    if last and when == "before":
        os._exit(9)
    result = real(*args, **kwargs)
    if last:
        os._exit(9)
    return result
setattr(owner, name, stop)
archive.restore(Path(file), replace=replace == "True")
"""
PLACE = ("app.backup.swap", "place")
LIST = ("app.series.store", "_write")
FINISHED = ("app.backup.placed", "forget")


def name_of(point) -> str:
    return "-".join(map(str, point[1:]))


def run_until(file: Path, point, replace: bool = False) -> None:
    env = {**os.environ, "BOOKFORGE_DATA": str(get_settings().bookforge_data)}
    args = [sys.executable, "-c", STOPPED, str(file), str(replace), *map(str, point)]
    assert subprocess.run(args, cwd=BACKEND, env=env).returncode == 9


def bring_back(client, data: bytes) -> None:
    response = _upload(client, "/api/backup/import", data)
    assert response.status_code == 201, response.text


def book(slug: str) -> tuple:
    """All of the project, except that an import counts as a change of its settings."""
    entries, states, texts, project = content(slug)
    del texts["project.yaml"]
    return entries, states, texts, project.model_copy(update={"updated_at": project.created_at})


def kept() -> list[Path]:
    root = projects.projects_root().parent / ".restore"
    return [path for path in root.iterdir() if path.name.startswith(swap.DISPLACED)]


@pytest.fixture
def gone(client, trilogy, tmp_path) -> tuple[str, str, Path, tuple]:
    """The second volume is neither here nor in the list; its archive, and how it was."""
    series, _first, second, _third = trilogy
    file = tmp_path / "band.zip"
    file.write_bytes(_export(client, second))
    before = views(series), book(second)
    shutil.rmtree(take_away(second))
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    return series, second, file, before


@pytest.mark.parametrize(
    "point,joined",
    [
        ((*PLACE, 1, "before"), False),
        ((*PLACE, 1, "after"), False),
        ((*LIST, 1, "before"), False),
        ((*LIST, 1, "after"), True),
        ((*FINISHED, 1, "before"), True),
        ((*FINISHED, 1, "after"), True),
    ],
    ids=lambda value: name_of(value) if isinstance(value, tuple) else "",
)
def test_a_stop_before_a_missing_volume_has_joined(client, gone, point, joined):
    series, slug, file, before = gone
    others = views(series)
    run_until(file, point)
    swap.recover()
    if joined:
        assert (views(series), book(slug)) == before and kept() == []
    else:
        assert views(series) == others and projects.stored(slug) is None
        assert slug not in [p["slug"] for p in client.get("/api/projects").json()]
        assert len(kept()) == int(point != (*PLACE, 1, "before"))
        bring_back(client, file.read_bytes())
        assert (views(series), book(slug)) == before
    now = views(series), book(slug)
    swap.recover()  # Nothing is left to do
    assert (views(series), book(slug)) == now
    assert not [name for name in staging() if name.endswith(swap.RUNNING)]


@pytest.mark.parametrize(
    "point,joined", [((*PLACE, 2, "before"), False), ((*PLACE, 2, "after"), True)]
)
def test_a_stop_before_the_series_is_made(client, gone, point, joined):
    """The series of the archive is not on this computer."""
    series, slug, file, before = gone
    client.delete(f"/api/series/{series}")
    for other in list(before[0]):
        if other != slug:
            shutil.rmtree(projects.project_dir(other))
    run_until(file, point)
    swap.recover()
    if not joined:
        assert client.get("/api/series").json() == [] and projects.stored(slug) is None
        bring_back(client, file.read_bytes())
    assert book(slug) == before[1]
    assert views(series)[slug] == before[0][slug]


def test_a_stop_while_a_volume_of_the_list_is_imported(client, trilogy, tmp_path):
    """It never left the series, so it is a volume as soon as it is in place."""
    series, _first, second, _third = trilogy
    file = tmp_path / "band.zip"
    file.write_bytes(_export(client, second))
    before = views(series), book(second)
    shutil.rmtree(take_away(second))
    run_until(file, (*PLACE, 1, "after"))
    swap.recover()
    assert (views(series), book(second)) == before and staging_is_clean()


def staging_is_clean() -> bool:
    return kept() == [] and not [name for name in staging() if name.endswith(swap.RUNNING)]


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


def test_a_book_that_got_a_series_since_stays(client, gone):
    """Another BookForge was still running, so the repair had to wait."""
    series, slug, file, _before = gone
    run_until(file, (*PLACE, 1, "after"))
    assert client.post(f"/api/series/{series}/volumes", json={"project": slug}).status_code == 201
    now = book(slug)
    swap.recover()
    assert book(slug) == now and slug in series_store.get_series(series).volumes
    assert staging_is_clean()


def test_a_series_that_cannot_be_read_does_not_cost_the_book(client, gone, caplog):
    """Nothing says whether it is a volume: the next start looks again."""
    series, slug, file, before = gone
    run_until(file, (*LIST, 1, "after"))
    path = series_store.series_dir(series) / "series.yaml"
    text = path.read_text("utf-8")
    path.write_text("volumes: 3", "utf-8")
    swap.recover()
    assert projects.stored(slug) and kept() == []
    path.write_text(text, "utf-8")
    swap.recover()
    assert (views(series), book(slug)) == before and staging_is_clean()


def test_a_book_that_stays_without_its_series_is_not_taken_away_later(client, gone, monkeypatch):
    """The author was told so, and to import it again; until then it is a book like any other."""
    _series, slug, file, _before = gone

    def full(updated) -> None:
        raise PermissionError(13, "in use")

    with monkeypatch.context() as patch:
        patch.setattr(series_store, "_write", full)
        Moves(patch, failing=lasting(2))
        response = _upload(client, "/api/backup/import", file.read_bytes())
    assert response.json()["detail"]["code"] == "backup.import_incomplete"
    now = book(slug)
    swap.recover()
    assert book(slug) == now and staging_is_clean()


def test_a_book_without_a_series_needs_no_note(client, project, tmp_path):
    slug = project["slug"]
    file = tmp_path / "buch.zip"
    file.write_bytes(_export(client, slug))
    before = book(slug)
    shutil.rmtree(projects.project_dir(slug))
    run_until(file, (*PLACE, 1, "after"))
    swap.recover()
    assert book(slug) == before and staging_is_clean()


def test_a_finished_removal_does_not_catch_the_book_that_came_back(client, gone):
    """The note of the removal is older than the import."""
    series, slug, file, before = gone
    root = projects.projects_root().parent / ".restore"
    run_until(file, (*LIST, 1, "after"))
    plan = {slug: {"settings": {}, "entries": []}}
    jsonfile.write_json(root / f"leaving-{slug}.1", {"series": series, "plan": plan})
    swap.recover()
    assert (views(series), book(slug)) == before
