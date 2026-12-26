"""When something goes wrong, the author's work survives: a restore that cannot finish, a backup
folder that is gone, BookForge stopped in the middle of an adoption, and a rule deleted on one
device and edited on the other. Errors are caused in the file system, not in our own code."""

import os
import shutil
import subprocess
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.backup import auto
from app.chapters import store as chapters
from app.config import get_settings
from app.learning import service as learning
from app.learning.models import RuleCreate, RuleUpdate
from app.main import create_app
from app.projects import store as projects
from app.sync import service as sync
from tests.helpers.backup import _export, _upload
from tests.helpers.series import write_book
from tests.helpers.variants import adopt, branch, dump, files
from tests.workflow import accept


@pytest.fixture
def written(client, project) -> str:
    """A book of two approved chapters."""
    write_book(project["slug"], ["Eins.", "Zwei."])
    return project["slug"]


@pytest.fixture
def backup_folder(client, tmp_path) -> Path:
    """Automatic backups go here, proven to be a temporary folder."""
    folder = tmp_path / "cloud"
    data = {"enabled": True, "folder": str(folder), "keep": 5}
    assert client.put("/api/backup/settings", json=data).status_code == 200
    assert auto.backup_root().resolve().is_relative_to(tmp_path.resolve())
    return folder


@contextmanager
def unusable(folder: Path) -> Iterator[None]:
    """The folder is gone and cannot be made again, as with a drive that is not connected."""
    away = folder.with_name(f"{folder.name}-away")
    folder.replace(away)
    folder.write_text("in the way", "utf-8")
    yield
    folder.unlink()
    away.replace(folder)


def state(slug: str) -> tuple:
    return dump(slug), files(slug)


def edit(slug: str) -> None:
    """Work that is in no backup yet."""
    chapters.reopen(slug, 2)
    chapters.add_version(slug, 2, "Nur hier.", "manual")


# --- Restore ------------------------------------------------------------------------------


def test_a_restore_that_cannot_move_into_place_keeps_the_old_project(
    client, written, backup_folder, monkeypatch
):
    name = client.post(f"/api/projects/{written}/backups").json()["name"]
    edit(written)
    before, folder = state(written), projects.project_dir(written)
    real, moved_out, refused = os.replace, [], []

    def replace(source, target, **kwargs):
        """Only what was in the project's place before may go there."""
        if Path(target) == folder and Path(source) not in moved_out:
            refused.append(source)
            raise PermissionError(13, "Access is denied", str(target))
        real(source, target, **kwargs)
        if Path(source) == folder:
            moved_out.append(Path(target))

    url = f"/api/projects/{written}/backups/{name}/restore"
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", replace)
        quiet = TestClient(client.app, raise_server_exceptions=False)
        assert quiet.post(url, json={"mode": "replace"}).is_error
    assert refused and moved_out
    assert folder.is_dir() and state(written) == before

    # The refused move was the only obstacle
    assert client.post(url, json={"mode": "replace"}).status_code == 200
    assert chapters.current_content(written, 2) == "Zwei."


def test_a_restore_without_a_safety_backup_changes_nothing(client, written, backup_folder):
    archive = _export(client, written)
    edit(written)
    before = state(written)
    with unusable(backup_folder):
        response = _upload(client, "/api/backup/import", archive, replace=True)
        assert response.status_code == 409, response.text
        assert response.json()["detail"]["code"] == "backup.folder_unreachable"
        assert state(written) == before

    # The missing folder was the only obstacle
    response = _upload(client, "/api/backup/import", archive, replace=True)
    assert response.status_code == 201, response.text
    assert (backup_folder / written / response.json()["safety_backup"]).is_file()
    assert chapters.current_content(written, 2) == "Zwei."


# --- Approval -----------------------------------------------------------------------------


def test_an_approval_succeeds_without_a_usable_backup_folder(client, book, claude, backup_folder):
    write_book(book, ["Eins.", "Zwei."], approve=False)
    with unusable(backup_folder):
        response = accept(client, book, 1)
        assert response.status_code == 200, response.text
        listed = client.get(f"/api/projects/{book}/backups")
        assert listed.json()["detail"]["code"] == "backup.folder_unreachable"
    chapter = client.get(f"/api/projects/{book}/chapters/1").json()
    assert (chapter["status"], chapter["content"]) == ("approved", "Eins.")

    # Backups were on: with the folder back, the next approval makes one
    assert accept(client, book, 2).status_code == 200
    (backup,) = client.get(f"/api/projects/{book}/backups").json()
    assert (backup["reason"], backup["approved"]) == ("auto", 2)


# --- Start --------------------------------------------------------------------------------


@pytest.fixture
def quiet_start(monkeypatch) -> Iterator[None]:
    """The start of the app does no work in the background: nothing to sync with, whatever the
    `.env` of this machine says, and no retraining. No thread is left running."""
    monkeypatch.setenv("BOOKFORGE_SYNC_REPO", "")
    get_settings.cache_clear()
    before = threading.enumerate()
    yield
    for thread in threading.enumerate():
        if thread not in before:
            thread.join(5)
            assert not thread.is_alive(), f"{thread.name} is still running"


def test_the_start_repairs_an_interrupted_adoption(
    client, written, quiet_start, tmp_path, monkeypatch
):
    variant = branch(client, written, 2)
    chapters.add_version(variant, 2, "Eigene Wendung.", "generated")
    before = state(written), state(variant)
    folder, stopped, real = projects.project_dir(written), tmp_path / "stopped", os.replace

    def replace(source, target, **kwargs):
        """Keeps the data as it is on disk if BookForge stops with the original moved away."""
        real(source, target, **kwargs)
        if Path(source) == folder:
            shutil.copytree(get_settings().bookforge_data, stopped)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", replace)
        adopt(client, variant)

    monkeypatch.setenv("BOOKFORGE_DATA", str(stopped))
    get_settings.cache_clear()
    assert projects.stored(written) is None and projects.stored(variant)
    with TestClient(create_app()) as started:
        assert started.get(f"/api/projects/{written}").status_code == 200
        assert (state(written), state(variant)) == before
        # And the author can adopt the variant after all
        adopt(started, variant)
    assert chapters.current_content(written, 2) == "Eigene Wendung."


# --- Sync ---------------------------------------------------------------------------------


@pytest.fixture
def device(tmp_path, monkeypatch):
    """Switches between devices that sync with the same local repository."""
    remote = tmp_path / "remote.git"
    command = ["git", "init", "--quiet", "--bare", "--initial-branch", "main", str(remote)]
    subprocess.run(command, check=True)

    def use(name: str) -> None:
        monkeypatch.setenv("BOOKFORGE_DATA", str(tmp_path / name))
        monkeypatch.setenv("BOOKFORGE_SYNC_REPO", str(remote))
        monkeypatch.setenv("BOOKFORGE_DEVICE_NAME", name)
        get_settings.cache_clear()

    return use


@pytest.mark.skipif(shutil.which("git") is None, reason="git missing")
@pytest.mark.parametrize("order", ["ab", "ba"], ids=["deletion first", "edit first"])
def test_a_rule_edited_after_its_deletion_elsewhere_stays(device, order):
    """The later change wins on both devices, whichever of them syncs first."""
    device("a")
    rule = learning.create_rule(RuleCreate(text="Kurze Sätze.", genre="fantasy"))
    sync.push()
    device("b")
    sync.pull()

    device("a")
    learning.delete_rule(rule.id)
    device("b")
    sync.pull()  # nothing to see yet; also puts the edit clearly after the deletion
    (same,) = learning.list_rules()
    edited = learning.update_rule(same.id, RuleUpdate(text="Kurze Sätze, nicht abgehackt."))

    for name in order:
        device(name)
        sync.push()
    for name in "ab":
        device(name)
        sync.pull()
        (left,) = learning.list_rules()
        assert left.model_dump(exclude={"id"}) == edited.model_dump(exclude={"id"}), name
        assert sync.status().pending == 0
