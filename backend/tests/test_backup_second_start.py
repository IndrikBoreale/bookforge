"""A second start while BookForge runs repairs nothing (#483): it would take the work of the first
one for interrupted. The lock ends with its process, however that ends."""

import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import instance, swap
from app.config import get_settings
from app.projects import store as projects
from tests.helpers import backup as backup_helpers
from tests.helpers.backup import _export, _upload
from tests.helpers.files import Moves

script = backup_helpers.script
BACKEND = Path(__file__).resolve().parents[1]
RECOVER = "from app.backup import swap; swap.recover()"
HOLD = "from app.backup import instance; print(instance.hold(), flush=True); input()"


def start(code: str, **kwargs) -> subprocess.Popen:
    """Another process with the same data folder, which is a temporary one."""
    env = {**os.environ, "BOOKFORGE_DATA": str(get_settings().bookforge_data)}
    return subprocess.Popen([sys.executable, "-c", code], cwd=BACKEND, env=env, **kwargs)


@contextmanager
def another_bookforge():
    pipes = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "text": True}
    process = start(HOLD, **pipes)
    try:
        assert process.stdout.readline().strip() == "True"
        yield process
    finally:
        process.kill()
        process.communicate()


def unfinished(slug: str) -> Path:
    """A replacement that was interrupted: the old project is not in its place."""
    old = projects.projects_root().parent / ".restore" / f"{swap.REPLACED}{slug}.1"
    old.parent.mkdir(exist_ok=True)
    projects.project_dir(slug).replace(old)
    old.with_name(old.name + swap.RUNNING).touch()
    return old


@pytest.mark.parametrize("moment", ["place-empty", "not-finished"])
def test_a_second_start_leaves_a_running_replacement_alone(
    client, project, script, moment, monkeypatch
):
    slug = project["slug"]
    data = _export(client, slug)
    jsonfile.write_text(script, "The new idea")
    restore, finish = projects.projects_root().parent / ".restore", swap._finish
    seen = []

    def second_start() -> None:
        before = sorted(p.relative_to(restore.parent) for p in restore.parent.rglob("*"))
        assert start(RECOVER).wait(60) == 0
        after = sorted(p.relative_to(restore.parent) for p in restore.parent.rglob("*"))
        seen.append(before == after)

    def finishing(old) -> None:
        second_start()
        finish(old)

    if moment == "place-empty":
        Moves(monkeypatch, before=lambda number: second_start() if number == 2 else None)
    else:
        monkeypatch.setattr(swap, "_finish", finishing)
    response = _upload(client, "/api/backup/import", data, replace=True)
    assert response.status_code == 201, response.text
    assert seen == [True]
    assert script.read_text("utf-8") == "The old idea" and list(restore.iterdir()) == []


def test_repairs_once_the_other_one_was_killed(client, project, caplog):
    """As after a crash: the file is still there, the lock is not."""
    slug = project["slug"]
    old = unfinished(slug)
    with another_bookforge() as process:
        swap.recover()
        assert old.is_dir() and "Another BookForge" in caplog.text
        process.kill()
        process.wait(10)
        assert (get_settings().bookforge_data / instance.LOCK_FILE).exists()
        swap.recover()
    assert projects.stored(slug) and not old.exists()


def test_a_bookforge_on_another_data_folder_does_not_matter(client, project, tmp_path, monkeypatch):
    slug = project["slug"]
    old = unfinished(slug)
    with monkeypatch.context() as patch:
        patch.setenv("BOOKFORGE_DATA", str(tmp_path / "other"))
        (tmp_path / "other").mkdir()
        get_settings.cache_clear()
        with another_bookforge():
            assert not instance.hold()
            patch.undo()
            get_settings.cache_clear()
            swap.recover()
    assert projects.stored(slug) and not old.exists()


def test_a_folder_without_locks_is_repaired_as_before(client, project, monkeypatch, caplog):
    """Some network drives have none."""
    old = unfinished(project["slug"])

    def fail(file) -> None:
        raise OSError(95, "not supported")

    monkeypatch.setattr(instance, "_lock", fail)
    swap.recover()
    assert projects.stored(project["slug"]) and not old.exists()
    assert "not supported" in caplog.text


def test_the_first_start_waits_for_nothing_and_the_folder_can_be_copied(client, tmp_path):
    started = time.monotonic()
    assert instance.hold(wait=True) and instance.hold(wait=True)
    assert time.monotonic() - started < 0.5
    # Windows refuses to read a locked part of a file
    copy = shutil.copytree(get_settings().bookforge_data, tmp_path / "copy")
    copied = subprocess.run(
        [sys.executable, "-c", f"print(open({str(copy / instance.LOCK_FILE)!r}, 'rb').read())"],
        capture_output=True,
        text=True,
    )
    assert copied.stdout.strip() == "b''"
