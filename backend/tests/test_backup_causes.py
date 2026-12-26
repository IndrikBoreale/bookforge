"""A backup that cannot be written names what is in the way (#477): a file of the project, a full
disk or the backup folder. Nothing is replaced, deleted or left behind."""

import errno
import sqlite3
import zipfile
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import auto, pack
from app.config import get_settings
from app.projects import store as projects
from tests.helpers import backup as backup_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.files import lock_reads, record_pauses, refuse_copies
from tests.helpers.variants import dump, files

script = backup_helpers.script
saga = backup_helpers.saga
FULL = OSError(errno.ENOSPC, "disk full")


@pytest.fixture
def slug(client, project, script, tmp_path) -> str:
    assert auto.backup_root().resolve().is_relative_to(tmp_path.resolve())
    return project["slug"]


def detail(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    assert response.json()["detail"]["code"] == code
    return response.json()["detail"]["params"]


def left_behind() -> list[Path]:
    data = get_settings().bookforge_data
    written = [p for p in auto.backup_root().rglob("*") if p.is_file()]
    return written + list((data / ".restore").iterdir())


def back_up(client, slug: str):
    return client.post(f"/api/projects/{slug}/backups")


def test_a_locked_file_is_named_and_the_folder_is_not_blamed(client, slug, monkeypatch, caplog):
    pauses = refuse_copies(monkeypatch, "idee.md")
    params = detail(back_up(client, slug), 409, "backup.unreadable")
    assert params == {"title": "Die Nebelküste", "file": f"projects/{slug}/script/idee.md"}
    assert pauses and "used by another process" in caplog.text
    assert left_behind() == []


def test_an_export_names_the_locked_file_too(client, slug, monkeypatch):
    refuse_copies(monkeypatch, "idee.md")
    detail(client.post(f"/api/projects/{slug}/backup/export"), 409, "backup.unreadable")


def test_a_locked_project_file_is_named(client, slug, monkeypatch):
    lock_reads(monkeypatch, "project.yaml", times=float("inf"))
    params = detail(back_up(client, slug), 409, "backup.unreadable")
    assert params == {"title": slug, "file": f"projects/{slug}/project.yaml"}


def test_a_locked_file_of_the_series_is_named(client, saga, monkeypatch):
    series, first, _second = saga
    refuse_copies(monkeypatch, "series.yaml")
    params = detail(back_up(client, first), 409, "backup.unreadable")
    assert params["file"] == f"series/{series}/series.yaml"


def sqlite_error(code: int) -> sqlite3.OperationalError:
    error = sqlite3.OperationalError("no database for you")
    error.sqlite_errorcode = code
    return error


@pytest.mark.parametrize(
    "code", [sqlite3.SQLITE_CANTOPEN, sqlite3.SQLITE_BUSY, sqlite3.SQLITE_IOERR_READ]
)
def test_a_locked_database_is_named(client, slug, code, monkeypatch, caplog):
    dump(slug)  # creates the database

    def fail(*args):
        raise sqlite_error(code)

    monkeypatch.setattr(pack, "_snapshot_db", fail)
    params = detail(back_up(client, slug), 409, "backup.unreadable")
    assert params["file"] == f"projects/{slug}/project.db"
    assert "no database for you" in caplog.text


@pytest.mark.parametrize("where", ["copy", "database", "archive"])
def test_a_full_disk_is_named_with_its_folder(client, slug, where, monkeypatch, caplog):
    dump(slug)

    def fail(*args, **kwargs):
        raise sqlite_error(sqlite3.SQLITE_FULL) if where == "database" else FULL

    if where == "copy":
        refuse_copies(monkeypatch, "idee.md", FULL)
    elif where == "database":
        monkeypatch.setattr(pack, "_snapshot_db", fail)
    else:
        monkeypatch.setattr(zipfile.ZipFile, "write", fail)
    params = detail(back_up(client, slug), 507, "backup.disk_full")
    data = get_settings().bookforge_data
    assert params == {"folder": str(auto.backup_root() / slug if where == "archive" else data)}
    assert ("no database" if where == "database" else "disk full") in caplog.text
    assert left_behind() == []


def test_a_target_that_cannot_be_written_is_the_folder(client, slug, monkeypatch, caplog):
    def fail(*args, **kwargs):
        raise PermissionError(errno.EACCES, "write-protected")

    monkeypatch.setattr(zipfile.ZipFile, "write", fail)
    params = detail(back_up(client, slug), 400, "backup.folder_invalid")
    assert params == {"folder": str(auto.backup_root() / slug)}
    assert "write-protected" in caplog.text


def test_a_work_folder_that_cannot_be_written_is_not_the_projects_fault(client, slug, monkeypatch):
    real = jsonfile.copy

    def fail(source, target):
        if source.name == "idee.md":
            raise PermissionError(errno.EACCES, "no access", str(target))
        real(source, target)

    monkeypatch.setattr(jsonfile, "copy", fail)
    params = detail(back_up(client, slug), 500, "backup.work_folder")
    assert params == {"folder": str(get_settings().bookforge_data)}


@pytest.mark.parametrize("name", ["_file_list", "_db_summary"])
def test_a_copy_that_cannot_be_read_is_not_blamed_on_the_folder(client, slug, name, monkeypatch):
    def fail(*args):
        raise PermissionError(errno.EACCES, "scanned", str(pack._staging_root() / "export-1" / "0"))

    monkeypatch.setattr(pack, name, fail)
    detail(back_up(client, slug), 500, "backup.work_folder")


def test_a_copy_that_cannot_be_archived_is_not_blamed_on_the_folder(client, slug, monkeypatch):
    def fail(archive, path, *args):
        raise PermissionError(errno.EACCES, "scanned", str(path))

    monkeypatch.setattr(zipfile.ZipFile, "write", fail)
    detail(back_up(client, slug), 500, "backup.work_folder")


def test_a_work_folder_that_cannot_be_made_is_named(client, slug, monkeypatch):
    (get_settings().bookforge_data / ".restore").write_text("in the way", "utf-8")
    detail(back_up(client, slug), 500, "backup.work_folder")


def test_a_finished_archive_that_is_scanned_for_a_moment_is_waited_for(client, slug, monkeypatch):
    """A virus scanner or a sync program opens a new file at once."""
    pauses, real, failed = record_pauses(monkeypatch), Path.replace, []

    def replace(path, target):
        if path.name.endswith(".part") and not failed:
            failed.append(path)
            raise PermissionError(errno.EACCES, "scanned")
        return real(path, target)

    monkeypatch.setattr(Path, "replace", replace)
    assert back_up(client, slug).status_code == 201 and failed and pauses


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [(None, 409, "backup.unreadable"), (FULL, 507, "backup.disk_full")],
    ids=["locked", "full"],
)
def test_an_import_without_its_safety_backup_replaces_nothing(
    client, slug, script, error, status, code, monkeypatch
):
    data = _export(client, slug)
    jsonfile.write_text(script.with_name("neu.md"), "Only here")
    before = (dump(slug), files(slug))
    refuse_copies(monkeypatch, "neu.md", error)
    detail(_upload(client, "/api/backup/import", data, replace=True), status, code)
    assert (dump(slug), files(slug)) == before and left_behind() == []
    assert projects.stored(slug)
