"""A backup folder that is set but not there (#474), e.g. on an unplugged drive, is told apart
from a project without backups; restoring and deleting do not claim that the backup is gone."""

import threading
import time
from pathlib import Path

import pytest

from app.backup import auto, reach
from app.errors import AppError
from app.projects import store as projects


@pytest.fixture
def drive(client, tmp_path) -> Path:
    folder = tmp_path / "drive" / "backups"
    data = {"enabled": True, "folder": str(folder), "keep": 5}
    assert client.put("/api/backup/settings", json=data).status_code == 200
    assert auto.backup_root() == folder
    return folder


@pytest.fixture
def slug(drive, project) -> str:
    return project["slug"]


def unplug(folder: Path) -> Path:
    return folder.parent.rename(folder.parent.with_name("unplugged"))


def unreachable(response, folder: Path) -> None:
    assert response.status_code == 409, response.text
    detail = {"code": "backup.folder_unreachable", "params": {"folder": str(folder)}}
    assert response.json()["detail"] == detail


def test_the_list_says_that_the_folder_is_not_there(client, slug, drive):
    name = auto.create_backup(slug).name
    away = unplug(drive)
    unreachable(client.get(f"/api/projects/{slug}/backups"), drive)
    # Plugged in again: everything is as before
    away.rename(drive.parent)
    assert [b["name"] for b in client.get(f"/api/projects/{slug}/backups").json()] == [name]


def test_restore_and_delete_do_not_say_that_the_backup_is_gone(client, slug, drive):
    name = auto.create_backup(slug).name
    away = unplug(drive)
    url = f"/api/projects/{slug}/backups/{name}"
    unreachable(client.delete(url), drive)
    for mode in ("replace", "copy"):
        unreachable(client.post(f"{url}/restore", json={"mode": mode}), drive)
    away.rename(drive.parent)
    assert client.delete(url).status_code == 204


def test_a_drive_unplugged_while_the_list_is_read_is_no_empty_list(
    client, slug, drive, monkeypatch
):
    auto.create_backup(slug)

    def read(path):
        unplug(drive)
        raise FileNotFoundError(path)

    monkeypatch.setattr(auto, "read_book", read)
    unreachable(client.get(f"/api/projects/{slug}/backups"), drive)


@pytest.mark.parametrize("error", [PermissionError(13, "locked drive"), OSError(22, "no network")])
def test_a_folder_that_cannot_be_looked_at_is_unreachable(client, slug, drive, error, monkeypatch):
    real = Path.iterdir

    def fail(path):
        if path == drive / slug:
            raise error
        return real(path)

    monkeypatch.setattr(Path, "iterdir", fail)
    (drive / slug).mkdir()
    unreachable(client.get(f"/api/projects/{slug}/backups"), drive)


@pytest.mark.parametrize("reason", ["auto", "manual", "pre-restore"])
def test_a_backup_does_not_make_a_new_folder_in_the_old_place(client, slug, drive, reason):
    """The folder was moved: with an empty new one the backups would look lost again."""
    auto.create_backup(slug)
    unplug(drive)
    if reason == "auto":
        auto.auto_backup_safely(slug)
    else:
        with pytest.raises(AppError, match="backup.folder_unreachable"):
            auto.create_backup(slug, reason)
    assert not drive.exists()
    unreachable(client.get(f"/api/projects/{slug}/backups"), drive)
    # Saving the settings makes it again: the author wants it there
    data = {"enabled": True, "folder": str(drive), "keep": 5}
    assert client.put("/api/backup/settings", json=data).status_code == 200
    assert client.post(f"/api/projects/{slug}/backups").status_code == 201


def test_a_backup_waits_for_a_drive_that_wakes_up(client, slug, drive, monkeypatch):
    """Only a page must not wait long: an automatic backup would otherwise never be made."""
    monkeypatch.setattr(reach, "WAIT_SECONDS", 0.05)
    real, awake = Path.is_dir, time.monotonic() + 1

    def is_dir(path):
        if path == drive:
            time.sleep(max(0, awake - time.monotonic()))
        return real(path)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "is_dir", is_dir)
        unreachable(client.get(f"/api/projects/{slug}/backups"), drive)
        auto.auto_backup_safely(slug)
    assert [b.reason for b in auto.list_backups(slug)] == ["auto"]


def test_no_backups_yet_is_no_error(client, slug, drive):
    """The folder is there, only the subfolder of the project is missing."""
    assert client.get(f"/api/projects/{slug}/backups").json() == []


def test_a_default_folder_that_is_not_there_yet_is_no_error(client, project):
    slug = project["slug"]
    assert not auto.backup_root().exists()
    assert client.get(f"/api/projects/{slug}/backups").json() == []
    name = f"{slug}_20260101-120000-000000_manual{auto.SUFFIX}"
    response = client.delete(f"/api/projects/{slug}/backups/{name}")
    assert response.json()["detail"]["code"] == "backup.not_found"


def test_a_drive_that_does_not_answer_is_not_waited_for(client, slug, drive, monkeypatch):
    """A network drive that is gone can keep Windows busy for a minute."""
    monkeypatch.setattr(reach, "WAIT_SECONDS", 0.05)
    plugged_in, looks, real = threading.Event(), [], Path.is_dir

    def is_dir(path):
        if path == drive:
            looks.append(path)
            plugged_in.wait(10)
        return real(path)

    monkeypatch.setattr(Path, "is_dir", is_dir)
    started = time.monotonic()
    for _ in range(3):
        unreachable(client.get(f"/api/projects/{slug}/backups"), drive)
    # Nor does a new project, which asks whether its slug has backups
    assert (
        client.post("/api/projects", json={"title": "Neu", "genre": "fantasy"}).status_code == 201
    )
    assert time.monotonic() - started < 5
    assert len(looks) == 1  # not one more waiting thread per request
    plugged_in.set()
    deadline = time.monotonic() + 5
    while client.get(f"/api/projects/{slug}/backups").status_code != 200:
        assert time.monotonic() < deadline
    assert projects.stored(slug)
