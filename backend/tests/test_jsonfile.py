import json
from concurrent.futures import ThreadPoolExecutor

import pytest

from app import jsonfile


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
