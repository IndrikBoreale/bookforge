"""An import of a volume that a stop interrupts: a real process ends at a given moment."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from app.backup import swap
from app.config import get_settings
from app.projects import store as projects
from tests.helpers.backup import _export, _upload
from tests.helpers.series_delete import content, staging, take_away
from tests.helpers.series_order import views

BACKEND = Path(__file__).resolve().parents[2]

# Imports the archive, and the process ends before or after the given call of a function
STOPPED = """
import os, sys
from importlib import import_module
from pathlib import Path
from app.backup import archive
file, replace, module, name, number, when = sys.argv[1:]
owner = import_module(module)
real, calls = getattr(owner, name), []
def stop(*args, **kwargs):
    calls.append(args)
    last = len(calls) == int(number)
    if last and when == "before":
        os._exit(9)
    result = real(*args, **kwargs)
    if last:
        os._exit(9)
    return result
setattr(owner, name, stop)
archive.restore(Path(file), replace=replace == "True")
"""
PLACE = ("app.backup.swap", "place")
LIST = ("app.series.store", "_write")
FINISHED = ("app.backup.placed", "forget")


def name_of(point) -> str:
    return "-".join(map(str, point[1:]))


def run_until(file: Path, point, replace: bool = False) -> None:
    env = {**os.environ, "BOOKFORGE_DATA": str(get_settings().bookforge_data)}
    args = [sys.executable, "-c", STOPPED, str(file), str(replace), *map(str, point)]
    assert subprocess.run(args, cwd=BACKEND, env=env).returncode == 9


def bring_back(client, data: bytes) -> None:
    response = _upload(client, "/api/backup/import", data)
    assert response.status_code == 201, response.text


def book(slug: str) -> tuple:
    """All of the project, except that an import counts as a change of its settings."""
    entries, states, texts, project = content(slug)
    del texts["project.yaml"]
    return entries, states, texts, project.model_copy(update={"updated_at": project.created_at})


def kept() -> list[Path]:
    root = projects.projects_root().parent / ".restore"
    return [path for path in root.iterdir() if path.name.startswith(swap.DISPLACED)]


@pytest.fixture
def gone(client, trilogy, tmp_path) -> tuple[str, str, Path, tuple]:
    """The second volume is neither here nor in the list; its archive, and how it was."""
    series, _first, second, _third = trilogy
    file = tmp_path / "band.zip"
    file.write_bytes(_export(client, second))
    before = views(series), book(second)
    shutil.rmtree(take_away(second))
    assert client.delete(f"/api/series/{series}/volumes/{second}").status_code == 204
    return series, second, file, before


def staging_is_clean() -> bool:
    return kept() == [] and not [name for name in staging() if name.endswith(swap.RUNNING)]
