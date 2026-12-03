import json
from pathlib import Path

import pytest

from bookforge_ft.versions import is_local_client, resolve_adapter


def adapter(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "bookforge.json").write_text(json.dumps({"language": "de"}))
    return folder


def point(model_dir: Path, version: str) -> None:
    (model_dir / "current.json").write_text(json.dumps({"version": version}))


def test_folder_without_pointer_loads_as_before(tmp_path):
    adapter(tmp_path)
    assert resolve_adapter(tmp_path) == (tmp_path, None)


def test_pointer_selects_version(tmp_path):
    adapter(tmp_path)
    v1 = adapter(tmp_path / "versions" / "20261203-120000")
    point(tmp_path, "20261203-120000")
    assert resolve_adapter(tmp_path) == (v1, "20261203-120000")
    point(tmp_path, "manual")
    assert resolve_adapter(tmp_path) == (tmp_path, "manual")


@pytest.mark.parametrize("version", ["../other", "", "x/../../y", "v1.tmp"])
def test_invalid_pointer_is_rejected(tmp_path, version):
    point(tmp_path, version)
    with pytest.raises(ValueError, match="Invalid adapter version"):
        resolve_adapter(tmp_path)


def test_pointer_to_missing_version(tmp_path):
    point(tmp_path, "gone")
    with pytest.raises(FileNotFoundError, match="gone"):
        resolve_adapter(tmp_path)


def test_local_clients_only():
    assert is_local_client("127.0.0.1") and is_local_client("::1")
    assert is_local_client("::ffff:127.0.0.1")
    assert not is_local_client("192.168.1.20")
    assert not is_local_client(None)
