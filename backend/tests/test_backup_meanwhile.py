"""Backups (M14) while something else happens to the files of the project (#411)."""

import io
import json
import os
import zipfile
from hashlib import sha256
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import archive, auto
from app.errors import AppError
from app.projects import store as projects
from tests.helpers import backup as backup_helpers
from tests.helpers.backup import _export
from tests.helpers.files import on_read, record_pauses

script = backup_helpers.script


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
        # On Linux shutil.rmtree passes a file descriptor
        if not isinstance(path, int) and Path(path) == script.parent:
            _locked()
        return real(path)

    monkeypatch.setattr(os, "scandir", scandir)
    response = client.post(f"/api/projects/{project['slug']}/backup/export")
    assert response.json()["detail"]["code"] == "backup.unreadable"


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
    with pytest.raises(AppError, match="backup.unreadable"):
        archive.write_archive(project["slug"], target)
    assert list(target.parent.iterdir()) == []
    assert list((projects.projects_root().parent / ".restore").iterdir()) == []
