"""Backups and imports (M14) while something else happens to the files of the project (#411)."""

import io
import json
import shutil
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
from tests.helpers import backup as backup_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.files import on_read, record_pauses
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


class Moves:
    """Folder moves fail as on Windows while a file in the folder is open: `failing` says which
    ones, counted from 1. `before` is called ahead of a move with its number."""

    def __init__(self, monkeypatch, failing=(), before=None) -> None:
        self.count = 0
        real = Path.replace

        def replace(path, target):
            if not path.is_dir():
                return real(path, target)
            self.count += 1
            if before:
                before(self.count)
            if self.count in failing:
                raise PermissionError(13, "in use")
            return real(path, target)

        monkeypatch.setattr(Path, "replace", replace)
        record_pauses(monkeypatch)


ALWAYS = range(1, 1000)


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


@pytest.mark.parametrize("placed", [False, True], ids=["old-stays", "new-refused"])
def test_a_project_that_stays_in_use_is_kept_whole(client, newer, placed, monkeypatch, caplog):
    slug, data = newer
    before = _state(slug)
    # The old project moves away, the new one never gets in place, the old one comes back
    failing = range(2, 2 + jsonfile.REPLACE_ATTEMPTS) if placed else ALWAYS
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

    failing = range(3, 3 + jsonfile.REPLACE_ATTEMPTS) if back else ()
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
    Moves(monkeypatch, failing=range(3, 3 + jsonfile.REPLACE_ATTEMPTS))
    response = _import(client, data, replace=True)
    assert response.json()["detail"]["code"] == "backup.in_use"
    assert _state(first) == before and _staging() == []
    assert client.get("/api/series").json() == []


def test_a_stop_between_the_moves_is_repaired_at_the_next_start(client, newer, monkeypatch):
    slug, data = newer
    before, folder = _state(slug), projects.project_dir(slug)
    saved = folder.parent.parent / "saved"

    def stop(number: int) -> None:
        if number == 2:  # what would be on the disk now
            shutil.copytree(folder.parent.parent / ".restore", saved)

    Moves(monkeypatch, before=stop)
    assert _import(client, data, replace=True).status_code == 201
    monkeypatch.undo()
    [old] = saved.glob(f"{swap.REPLACED}{slug}.*")
    for stray in (False, True):
        shutil.rmtree(folder)
        if stray:
            jsonfile.write_text(folder / "craft" / "chapter-1.json", "{}")
        shutil.copytree(old, folder.parent.parent / ".restore" / old.name)
        swap.recover()
        assert _state(slug) == before and _staging() == []


def test_a_waiting_project_does_not_fail_the_import(client, newer, script, monkeypatch, caplog):
    """The project is replaced by then; the others are tried again at the next import."""
    slug, data = newer

    def fail() -> None:
        raise RuntimeError("other project")

    monkeypatch.setattr(glossary_ids, "map_waiting", fail)
    assert _import(client, data, replace=True).status_code == 201
    assert script.read_text("utf-8") == "The old idea" and "other project" in caplog.text
