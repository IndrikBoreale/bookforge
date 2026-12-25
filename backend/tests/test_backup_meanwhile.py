"""Backups and imports (M14) while something else happens to the files of the project (#411)."""

import errno
import io
import json
import os
import sqlite3
import threading
import time
import zipfile
from hashlib import sha256
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import archive, auto, glossary_ids, swap
from app.projects import store as projects
from app.series import store as series_store
from tests.helpers import backup as backup_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.files import ALWAYS, Moves, lasting, on_read, record_pauses
from tests.helpers.variants import dump, files

saga = backup_helpers.saga


@pytest.fixture
def script(client, project) -> Path:
    upload = {"files": ("idee.md", b"The old idea")}
    client.post(f"/api/projects/{project['slug']}/script", files=upload)
    return projects.project_dir(project["slug"]) / "script" / "idee.md"


def archived(data: bytes) -> dict[str, bytes]:
    """The files of the project, each checked against the manifest."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        listed = {f["path"]: f for f in json.loads(zf.read("manifest.json"))["files"]}
        content = {
            name.removeprefix("project/"): zf.read(name)
            for name in zf.namelist()
            if name != "manifest.json"
        }
    assert content.keys() == listed.keys()
    for name, file in listed.items():
        assert sha256(content[name]).hexdigest() == file["sha256"], name
        assert len(content[name]) == file["size"], name
    return content


def _locked() -> None:
    raise PermissionError("locked")


def test_waits_for_a_file_that_is_being_replaced(client, project, script, monkeypatch):
    pauses = record_pauses(monkeypatch)
    on_read(monkeypatch, "idee.md", before=_locked)
    assert archived(_export(client, project["slug"]))["script/idee.md"] == b"The old idea"
    assert len(pauses) == 1


def test_a_file_replaced_meanwhile_is_archived_in_one_state(client, project, script, monkeypatch):
    """The checksum and the content are of the same state, or the backup cannot be restored."""
    on_read(monkeypatch, "idee.md", after=lambda: jsonfile.write_text(script, "The new idea"))
    assert archived(_export(client, project["slug"]))["script/idee.md"] == b"The old idea"
    assert script.read_bytes() == b"The new idea"


def test_a_file_renamed_meanwhile_is_not_missing(client, project, script, monkeypatch):
    """Approving a chapter under another title does that."""
    renamed = script.with_name("zweite.md")
    on_read(monkeypatch, "idee.md", before=lambda: script.replace(renamed))
    content = archived(_export(client, project["slug"]))
    assert content["script/zweite.md"] == b"The old idea" and "script/idee.md" not in content


def test_a_file_renamed_after_the_listing_is_not_missing(client, project, script, monkeypatch):
    """Renamed while an earlier file is copied: neither name may be left out silently."""
    folder, renamed = script.parent.parent, script.with_name("zweite.md")
    (folder / "aaa.txt").write_text("x", "utf-8")
    on_read(monkeypatch, "aaa.txt", before=lambda: script.replace(renamed))
    assert archived(_export(client, project["slug"]))["script/zweite.md"] == b"The old idea"


def test_a_folder_that_cannot_be_read_makes_no_backup(client, project, script, monkeypatch):
    record_pauses(monkeypatch)
    real = os.scandir

    def scandir(path="."):
        if Path(path) == script.parent:
            _locked()
        return real(path)

    monkeypatch.setattr(os, "scandir", scandir)
    with pytest.raises(PermissionError):
        client.post(f"/api/projects/{project['slug']}/backup/export")


def test_the_longest_path_a_project_can_have_is_archived(client, project, script):
    """Windows allows 259 characters unless long paths are switched on."""
    folder = script.parent.parent
    name = "n" * (259 - len(str(folder)) - len("/script/.md")) + ".md"
    (folder / "script" / name[-240:]).write_text("x", "utf-8")
    assert archived(_export(client, project["slug"]))[f"script/{name[-240:]}"] == b"x"


def test_a_file_that_stays_locked_makes_no_backup(client, project, script, monkeypatch):
    """Never a backup that silently misses a file."""
    record_pauses(monkeypatch)
    real = jsonfile.shutil.copy2
    monkeypatch.setattr(
        jsonfile.shutil, "copy2", lambda s, t: _locked() if Path(s) == script else real(s, t)
    )
    target = auto.backup_root() / "x" / "x.bookforge.zip"
    with pytest.raises(PermissionError):
        archive.write_archive(project["slug"], target)
    assert list(target.parent.iterdir()) == []
    assert list((projects.projects_root().parent / ".restore").iterdir()) == []


# --- Importing over a project that is being read (#464) -------------------------------------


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
            monkeypatch.setattr(jsonfile, "retry", lambda action: None)  # no way back either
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


def test_a_project_that_could_not_come_back_does_so_at_the_next_start(client, saga, monkeypatch):
    series, slug, _second = saga
    data = _export(client, slug)
    client.delete(f"/api/series/{series}")
    before = _state(slug)
    # The series is refused, and then the new project does not leave the place
    Moves(monkeypatch, failing=range(3, 1000))
    with pytest.raises(RuntimeError, match="could not be put back"):
        _import(client, data, replace=True)
    monkeypatch.undo()
    swap.recover()
    assert _state(slug) == before


def test_a_finished_replacement_is_kept_at_the_next_start(client, newer, script, monkeypatch):
    """Only the leftover goes, also one that could not be deleted completely."""
    slug, data = newer
    root = script.parents[3] / ".restore"
    with monkeypatch.context() as patch:
        patch.setattr(swap.shutil, "rmtree", lambda *args, **kwargs: None)
        assert _import(client, data, replace=True).status_code == 201
    [old] = root.glob(f"{swap.REPLACED}*")
    (old / "project.yaml").unlink()
    for name in ("export-1", "import-1", "stray-1", "old-1"):
        (root / name).mkdir(exist_ok=True)
    now = _state(slug)
    swap.recover()
    assert _state(slug) == now and script.read_text("utf-8") == "The old idea"
    # Older versions left a project itself under this name
    assert [path.name for path in _staging()] == ["old-1"]


def test_one_project_that_cannot_be_repaired_does_not_stop_the_others(
    client, newer, monkeypatch, caplog
):
    slug, _data = newer
    folder, before = projects.project_dir(slug), _state(slug)
    root = folder.parent.parent / ".restore"
    (root / f"{swap.REPLACED}aaa.1").mkdir(parents=True)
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
