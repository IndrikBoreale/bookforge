import errno
import io
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import jsonfile
from app.config import get_settings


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


def _lock_reads(monkeypatch, name: str, times: float) -> list[float]:
    """The first `times` reads of files called `name` fail like on Windows while the file is
    replaced. Returns the pauses of the retries, which are recorded instead of waited for."""
    pauses: list[float] = []
    failures = 0
    real = Path.read_text

    def read_text(path, *args, **kwargs):
        nonlocal failures
        if path.name == name and failures < times:
            failures += 1
            raise PermissionError("locked")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    monkeypatch.setattr(jsonfile, "time", SimpleNamespace(sleep=pauses.append))
    return pauses


def test_project_is_read_while_it_is_saved(client, project, monkeypatch):
    pauses = _lock_reads(monkeypatch, "project.yaml", times=1)
    response = client.get(f"/api/projects/{project['slug']}")
    assert response.json()["title"] == project["title"]
    assert len(pauses) == 1


def test_series_is_read_while_it_is_saved(client, monkeypatch):
    series = client.post("/api/series", json={"title": "Gezeiten", "genre": "fantasy"}).json()
    pauses = _lock_reads(monkeypatch, "series.yaml", times=1)
    response = client.get(f"/api/series/{series['slug']}")
    assert response.json()["title"] == "Gezeiten"
    assert len(pauses) == 1


@pytest.mark.parametrize("url", ["/api/projects", "/api/projects/{slug}"])
def test_project_that_stays_unreadable_is_an_error(client, project, monkeypatch, url):
    """Neither "not found" nor silently missing from the list."""
    pauses = _lock_reads(monkeypatch, "project.yaml", times=float("inf"))
    with pytest.raises(PermissionError):
        client.get(url.format(slug=project["slug"]))
    assert len(pauses) == jsonfile.REPLACE_ATTEMPTS - 1


def test_missing_project_is_reported_without_retries(client, monkeypatch):
    pauses = _lock_reads(monkeypatch, "project.yaml", times=0)
    assert client.get("/api/projects/nowhere").status_code == 404
    assert pauses == []


def _break_off_writes(monkeypatch, marker: str) -> None:
    """A write of a text containing `marker` stops halfway, as on a full disk. Patched below
    Path.write_text and os.fdopen, which both open through io.open."""
    real = io.open

    def opener(*args, **kwargs):
        file = real(*args, **kwargs)
        write = file.write

        def interrupted(data):
            if isinstance(data, str) and marker in data:
                write(data[: len(data) // 2])
                raise OSError(errno.ENOSPC, "disk full")
            return write(data)

        file.write = interrupted
        return file

    monkeypatch.setattr(io, "open", opener)


def _upload_script(client, project, content: bytes):
    files = {"files": ("idee.md", content)}
    return client.post(f"/api/projects/{project['slug']}/script", files=files)


def test_interrupted_upload_keeps_the_old_script(client, project, monkeypatch):
    _upload_script(client, project, b"The old idea")
    folder = get_settings().bookforge_data / "projects" / project["slug"] / "script"
    _break_off_writes(monkeypatch, "new idea")
    with pytest.raises(OSError, match="disk full"):
        _upload_script(client, project, b"The new idea, much longer than the old one")
    assert (folder / "idee.md").read_bytes() == b"The old idea"
    assert [p.name for p in folder.iterdir()] == ["idee.md"]


def test_script_is_read_while_it_is_saved(client, project, monkeypatch):
    _upload_script(client, project, b"The old idea")
    pauses = _lock_reads(monkeypatch, "idee.md", times=1)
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
