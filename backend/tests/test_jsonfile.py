import json
import os
import shutil
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import jsonfile
from app.config import get_settings
from app.projects import store as projects
from tests.helpers.files import break_off_writes, lock_reads


def test_concurrent_writers_and_readers_of_one_file(tmp_path):
    path = tmp_path / "doc.json"
    jsonfile.write_json(path, {"n": -1})

    def write(i: int) -> None:
        for j in range(50):
            jsonfile.write_json(path, {"n": i * 100 + j, "text": "x" * 2000})

    def read(_: int) -> None:
        for _ in range(100):
            assert "n" in json.loads(jsonfile.read_text(path))

    with ThreadPoolExecutor(12) as pool:
        futures = [pool.submit(write, i) for i in range(8)]
        futures += [pool.submit(read, i) for i in range(4)]
        for future in futures:
            future.result()
    assert "n" in json.loads(path.read_text("utf-8"))
    # No temporary file is left behind
    assert [p.name for p in tmp_path.iterdir()] == ["doc.json"]


def test_failed_write_leaves_the_old_file_and_no_temp_file(tmp_path, monkeypatch):
    path = tmp_path / "doc.json"
    jsonfile.write_json(path, {"old": True})

    def locked(self, target):
        raise PermissionError("locked")

    monkeypatch.setattr(jsonfile, "REPLACE_ATTEMPTS", 2)
    monkeypatch.setattr(jsonfile.time, "sleep", lambda _s: None)
    monkeypatch.setattr(type(path), "replace", locked)
    with pytest.raises(PermissionError):
        jsonfile.write_json(path, {"old": False})
    assert json.loads(path.read_text("utf-8")) == {"old": True}
    assert [p.name for p in tmp_path.iterdir()] == ["doc.json"]


def test_interrupted_bytes_leave_the_old_file_and_no_temp_file(tmp_path, monkeypatch):
    path = tmp_path / "deep" / "doc.bin"
    jsonfile.write_bytes(path, b"old\r\n")
    assert path.read_bytes() == b"old\r\n"
    break_off_writes(monkeypatch, "new")
    with pytest.raises(OSError, match="disk full"):
        jsonfile.write_bytes(path, b"new and longer")
    assert path.read_bytes() == b"old\r\n"
    assert [p.name for p in path.parent.iterdir()] == ["doc.bin"]


def test_line_ends_are_those_of_the_platform_or_fixed(tmp_path):
    path = tmp_path / "doc.txt"
    jsonfile.write_text(path, "a\nb\n")
    assert path.read_bytes() == f"a{os.linesep}b{os.linesep}".encode()
    jsonfile.write_text(path, "a\nb\n", newline="\n")
    assert path.read_bytes() == b"a\nb\n"


def test_bytes_and_copies_wait_for_a_locked_file(tmp_path, monkeypatch):
    path = tmp_path / "doc.bin"
    path.write_bytes(b"x")
    pauses = lock_reads(monkeypatch, "doc.bin", times=2)
    assert jsonfile.read_bytes(path) == b"x" and len(pauses) == 2

    real, calls = shutil.copy2, []

    def copy2(*args):
        calls.append(args)
        if len(calls) == 1:
            raise PermissionError("locked")
        return real(*args)

    monkeypatch.setattr(shutil, "copy2", copy2)
    jsonfile.copy(path, tmp_path / "copy.bin")
    assert (tmp_path / "copy.bin").read_bytes() == b"x" and len(calls) == 2


def test_project_is_read_while_it_is_saved(client, project, monkeypatch):
    pauses = lock_reads(monkeypatch, "project.yaml", times=1)
    response = client.get(f"/api/projects/{project['slug']}")
    assert response.json()["title"] == project["title"]
    assert len(pauses) == 1


def test_series_is_read_while_it_is_saved(client, monkeypatch):
    series = client.post("/api/series", json={"title": "Gezeiten", "genre": "fantasy"}).json()
    pauses = lock_reads(monkeypatch, "series.yaml", times=1)
    response = client.get(f"/api/series/{series['slug']}")
    assert response.json()["title"] == "Gezeiten"
    assert len(pauses) == 1


def test_project_that_stays_unreadable_is_an_error(client, project, monkeypatch):
    """Not "not found", and an error for whatever changes other books."""
    pauses = lock_reads(monkeypatch, "project.yaml", times=float("inf"))
    for read in (lambda: client.get(f"/api/projects/{project['slug']}"), projects.list_projects):
        pauses.clear()
        with pytest.raises(PermissionError):
            read()
        assert len(pauses) == jsonfile.REPLACE_ATTEMPTS - 1


def test_project_that_stays_unreadable_is_not_silently_missing(client, project, monkeypatch):
    """The list the pages show leaves it out, and the system status names it (M33)."""
    lock_reads(monkeypatch, "project.yaml", times=float("inf"))
    assert client.get("/api/projects").json() == []
    assert client.get("/api/health").json()["unreadable_projects"] == [project["slug"]]


def test_missing_project_is_reported_without_retries(client, monkeypatch):
    pauses = lock_reads(monkeypatch, "project.yaml", times=0)
    assert client.get("/api/projects/nowhere").status_code == 404
    assert pauses == []


def _upload_script(client, project, content: bytes):
    files = {"files": ("idee.md", content)}
    return client.post(f"/api/projects/{project['slug']}/script", files=files)


def test_interrupted_upload_keeps_the_old_script(client, project, monkeypatch):
    _upload_script(client, project, b"The old idea")
    folder = get_settings().bookforge_data / "projects" / project["slug"] / "script"
    break_off_writes(monkeypatch, "new idea")
    with pytest.raises(OSError, match="disk full"):
        _upload_script(client, project, b"The new idea, much longer than the old one")
    assert (folder / "idee.md").read_bytes() == b"The old idea"
    assert [p.name for p in folder.iterdir()] == ["idee.md"]


def test_script_is_read_while_it_is_saved(client, project, monkeypatch):
    _upload_script(client, project, b"The old idea")
    pauses = lock_reads(monkeypatch, "idee.md", times=1)
    response = client.get(f"/api/projects/{project['slug']}/script/idee.md")
    assert response.json()["content"] == "The old idea"
    assert len(pauses) == 1


@pytest.mark.parametrize(
    ("content", "text"),
    [
        ("Ärger süß 🐉\nZeile zwei\n".encode(), "Ärger süß 🐉\nZeile zwei\n"),
        (b"\xef\xbb\xbfone\r\ntwo\r\n", "one\ntwo\n"),
        (b"", ""),
    ],
    ids=["utf8-lf", "bom-crlf", "empty"],
)
def test_script_bytes_and_line_ends(client, project, content, text):
    """UTF-8 without BOM, with the line ends of the platform."""
    assert _upload_script(client, project, content).status_code == 201
    script = get_settings().bookforge_data / "projects" / project["slug"] / "script" / "idee.md"
    assert script.read_bytes() == text.replace("\n", os.linesep).encode()
    response = client.get(f"/api/projects/{project['slug']}/script/idee.md")
    assert response.json()["content"] == text
