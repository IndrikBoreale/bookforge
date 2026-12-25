"""Importing over a project that is being read (#464): the old project or the new one is there
as a whole, also after a stop at any moment. Folders are locked by `Moves` as on Windows."""

import errno
import os
import shutil
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import glossary_ids, swap
from app.projects import store as projects
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.files import ALWAYS, Moves, lasting, record_pauses
from tests.helpers.variants import dump, files

saga = backup_helpers.saga
script = backup_helpers.script


def _staging() -> list[Path]:
    return list((projects.projects_root().parent / ".restore").iterdir())


def _state(slug: str) -> tuple:
    return dump(slug), files(slug)


@pytest.fixture
def newer(client, project, script) -> tuple[str, bytes]:
    """The archive of an older state, and the project as it is now."""
    slug = project["slug"]
    data = _export(client, slug)
    jsonfile.write_text(script, "The new idea")
    return slug, data


def _import(client, data: bytes, **form):
    return _upload(client, "/api/backup/import", data, **form)


def test_replaces_a_project_whose_database_is_open_for_a_moment(client, newer, script):
    """With the real lock of Windows; Linux moves the folder all the same."""
    slug, data = newer
    dump(slug)  # creates the database
    opened = threading.Event()

    def read() -> None:
        conn = sqlite3.connect(projects.project_dir(slug) / "project.db")
        conn.execute("SELECT count(*) FROM chapters").fetchone()
        opened.set()
        time.sleep(0.4)
        conn.close()

    reader = threading.Thread(target=read)
    reader.start()
    opened.wait(5)
    response = _import(client, data, replace=True)
    reader.join()
    assert response.status_code == 201, response.text
    assert script.read_text("utf-8") == "The old idea" and _staging() == []


@pytest.mark.parametrize("move", [1, 2])
def test_waits_until_the_folder_can_be_moved(client, newer, script, move, monkeypatch):
    slug, data = newer
    Moves(monkeypatch, failing=[move])
    assert _import(client, data, replace=True).status_code == 201
    assert script.read_text("utf-8") == "The old idea" and _staging() == []


def test_waits_if_linux_finds_the_place_taken(client, newer, script, monkeypatch):
    """Windows calls it access denied, Linux and macOS a directory that is not empty."""
    slug, data = newer
    Moves(monkeypatch, failing=[2, 3], error=errno.ENOTEMPTY)
    assert _import(client, data, replace=True).status_code == 201
    assert script.read_text("utf-8") == "The old idea" and _staging() == []


@pytest.mark.parametrize("placed", [False, True], ids=["old-stays", "new-refused"])
def test_a_project_that_stays_in_use_is_kept_whole(client, newer, placed, monkeypatch, caplog):
    slug, data = newer
    before = _state(slug)
    # The old project moves away, the new one never gets in place, the old one comes back
    failing = lasting(2) if placed else ALWAYS
    Moves(monkeypatch, failing=failing)
    response = _import(client, data, replace=True)
    assert response.status_code == 409
    title = projects.get_project(slug).title
    assert response.json()["detail"] == {"code": "backup.in_use", "params": {"title": title}}
    assert _state(slug) == before and _staging() == []
    assert "in use" in caplog.text  # the reason is not lost


def test_an_import_that_fails_leaves_nothing(client, newer, monkeypatch):
    _slug, data = newer
    Moves(monkeypatch, failing=ALWAYS)
    response = _import(client, data, slug="kopie")
    assert response.json()["detail"]["code"] == "backup.in_use"
    assert not (projects.projects_root() / "kopie").exists() and _staging() == []


@pytest.mark.parametrize("back", [False, True], ids=["replaced", "put-back"])
def test_a_save_between_the_moves_does_not_block_them(client, newer, script, back, monkeypatch):
    """A request that still runs creates the folder anew with the one file it writes."""
    slug, data = newer
    before = _state(slug)

    def save(number: int) -> None:
        if number == 2:
            jsonfile.write_text(script.parent.parent / "craft" / "chapter-1.json", "{}")

    failing = lasting(3) if back else ()
    Moves(monkeypatch, failing=failing, before=save)
    response = _import(client, data, replace=True)
    if back:
        assert response.status_code == 409 and _state(slug) == before
    else:
        assert response.status_code == 201 and script.read_text("utf-8") == "The old idea"
        assert not (script.parent.parent / "craft").exists()
    assert _staging() == []


def test_the_old_project_comes_back_if_its_series_cannot(client, saga, monkeypatch):
    """The project is in place already when its series is created from the archive."""
    slug, first, _second = saga
    data = _export(client, first)
    client.delete(f"/api/series/{slug}")
    client.patch(f"/api/projects/{first}", json={"title": "Inzwischen anders"})
    before = _state(first)
    # 1 old away, 2 new in place, then the series folder
    Moves(monkeypatch, failing=lasting(3))
    response = _import(client, data, replace=True)
    assert response.json()["detail"]["code"] == "backup.in_use"
    assert _state(first) == before and _staging() == []
    assert client.get("/api/series").json() == []


@pytest.mark.parametrize("stray", [None, "craft/chapter-1.json", "project.yaml"])
@pytest.mark.parametrize("move", [2, 3], ids=["empty-place", "series-not-attached"])
def test_a_stop_while_replacing_is_repaired_at_the_next_start(
    client, saga, monkeypatch, move, stray
):
    """Whatever is in the place by then, the replacement had not finished."""
    series, slug, _second = saga
    data = _export(client, slug)
    client.delete(f"/api/series/{series}")
    client.patch(f"/api/projects/{slug}", json={"title": "Inzwischen anders"})
    before, folder = _state(slug), projects.project_dir(slug)
    yaml = (folder / "project.yaml").read_text("utf-8")

    class Stopped(BaseException):
        pass

    def stop(number: int) -> None:
        if number == move:
            monkeypatch.setattr(swap, "_put_back", lambda *args: None)  # no way back either
            raise Stopped

    Moves(monkeypatch, before=stop)
    with pytest.raises(Stopped):
        _import(client, data, replace=True)
    monkeypatch.undo()
    assert folder.exists() == (move == 3)
    if stray:
        jsonfile.write_text(folder / stray, yaml.replace("Inzwischen anders", "Einstellung"))
    swap.recover()
    assert _state(slug) == before
    # What was in the place is not deleted: the author may have gone on with it
    kept = [path.name for path in _staging()]
    assert len(kept) == int(move == 3 or stray is not None)
    assert all(name.startswith(swap.DISPLACED) for name in kept)


@pytest.fixture
def stuck(client, saga, monkeypatch) -> tuple[str, bytes, tuple]:
    """An import whose series is refused, and whose new project then does not leave the place."""
    series, slug, _second = saga
    data = _export(client, slug)
    client.delete(f"/api/series/{series}")
    before = _state(slug)
    with monkeypatch.context() as patch:
        Moves(patch, failing=range(3, 1000))
        response = _import(client, data, replace=True)
    assert response.status_code == 500
    assert response.json()["detail"] == {"code": "backup.not_put_back", "params": {"slug": slug}}
    return slug, data, before


def test_a_project_that_could_not_come_back_does_so_at_the_next_start(stuck):
    slug, _data, before = stuck
    swap.recover()
    assert _state(slug) == before


@pytest.mark.parametrize("empty", [False, True])
def test_a_retry_that_worked_is_not_undone_at_the_next_start(client, stuck, empty):
    """The author imports again instead of starting BookForge anew, and goes on writing."""
    slug, data, _before = stuck
    if empty:
        shutil.rmtree(projects.project_dir(slug))
    assert _import(client, data, replace=True).status_code == 201
    client.patch(f"/api/projects/{slug}", json={"title": "Weitergeschrieben"})
    now = _state(slug)
    swap.recover()
    assert _state(slug) == now
    # The former project is still there
    [kept] = _staging()
    assert kept.name.startswith(swap.DISPLACED) and (kept / "project.db").is_file()


def test_a_new_project_that_stays_without_its_series_says_so(client, saga, monkeypatch):
    series, slug, _second = saga
    data = _export(client, slug)
    client.delete(f"/api/series/{series}")
    shutil.rmtree(projects.project_dir(slug))
    Moves(monkeypatch, failing=range(2, 1000))
    response = _import(client, data)
    assert response.json()["detail"]["code"] == "backup.import_incomplete"


def test_a_replacement_is_finished_although_its_marker_is_locked(client, newer, monkeypatch):
    slug, data = newer
    record_pauses(monkeypatch)
    real = Path.unlink

    def unlink(path, *args, **kwargs):
        if path.name.endswith(swap.RUNNING):
            raise PermissionError(13, "in use")
        return real(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", unlink)
        assert _import(client, data, replace=True).status_code == 201
    now = _state(slug)
    swap.recover()
    assert _state(slug) == now and _staging() == []


DAY_AGO = time.time() - 25 * 3600


def test_the_start_removes_only_old_work_folders(client, newer, script):
    """A second start, while BookForge runs, must not take away what it works with."""
    root = script.parents[3] / ".restore"
    kinds = ("export", "import", "stray", "adopt", "variant", "discarded", "old", "displaced")
    for kind in kinds:
        for age in ("new", "old"):
            folder = root / f"{kind}-{age}"
            folder.mkdir()
            if age == "old":
                os.utime(folder, (DAY_AGO, DAY_AGO))
    swap.recover()
    recent = {f"{kind}-new" for kind in kinds}
    # `old-` was a project itself in older versions, `displaced-` may be all there is
    assert {path.name for path in _staging()} == recent | {"old-old", "displaced-old"}


@pytest.mark.parametrize("place", ["project", "empty"])
def test_a_leftover_of_an_older_version_never_becomes_a_project(client, newer, place):
    """It could not be deleted completely after its replacement had finished."""
    slug, _data = newer
    folder, now = projects.project_dir(slug), _state(slug)
    leftover = folder.parent.parent / ".restore" / f"{swap.REPLACED}{slug}.1"
    jsonfile.write_text(leftover / "script" / "idee.md", "x")
    if place == "empty":
        shutil.rmtree(folder)
    swap.recover()
    assert _staging() == []
    assert not folder.exists() if place == "empty" else _state(slug) == now


def test_one_project_that_cannot_be_repaired_does_not_stop_the_others(
    client, newer, monkeypatch, caplog
):
    slug, _data = newer
    folder, before = projects.project_dir(slug), _state(slug)
    root = folder.parent.parent / ".restore"
    jsonfile.write_text(root / f"{swap.REPLACED}aaa.1" / "project.yaml", "x")
    folder.replace(root / f"{swap.REPLACED}{slug}.1")
    Moves(monkeypatch, failing=lasting(1))
    swap.recover()
    assert _state(slug) == before and "aaa" in caplog.text


def test_a_leftover_of_a_series_does_not_block_the_import(client, saga):
    """#478: a series folder without its series.yaml."""
    slug, first, _second = saga
    data = _export(client, first)
    folder = series_store.series_dir(slug)
    client.delete(f"/api/series/{slug}")
    folder.mkdir(exist_ok=True)
    (folder / "series.db").write_bytes(b"left")
    assert _import(client, data, replace=True).status_code == 201
    assert [s["slug"] for s in client.get("/api/series").json()] == [slug]
    [kept] = _staging()
    assert (kept / "series.db").read_bytes() == b"left"


def test_a_waiting_project_does_not_fail_the_import(client, newer, script, monkeypatch, caplog):
    """The project is replaced by then; the others are tried again at the next import."""
    slug, data = newer

    def fail() -> None:
        raise RuntimeError("other project")

    monkeypatch.setattr(glossary_ids, "map_waiting", fail)
    assert _import(client, data, replace=True).status_code == 201
    assert script.read_text("utf-8") == "The old idea" and "other project" in caplog.text
