"""Backups (M14) while something else happens to the files of the project (#411)."""

import io
import json
import zipfile
from hashlib import sha256
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import archive, auto
from app.projects import store as projects
from tests.helpers.backup import _export
from tests.helpers.files import on_read, record_pauses


@pytest.fixture
def script(client, project) -> Path:
    files = {"files": ("idee.md", b"The old idea")}
    client.post(f"/api/projects/{project['slug']}/script", files=files)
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
    files = archived(_export(client, project["slug"]))
    assert files["script/zweite.md"] == b"The old idea" and "script/idee.md" not in files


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
