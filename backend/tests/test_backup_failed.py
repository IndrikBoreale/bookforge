"""An automatic backup that failed is remembered and told until a backup works again (#488)."""

import json
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app import hooks, jsonfile
from app.api import chapters as chapter_routes
from app.backup import auto, reach
from app.config import get_settings
from app.errors import conflict
from app.projects import store as projects
from tests.helpers.backup import _export, _upload
from tests.helpers.files import record_pauses
from tests.helpers.series import write_book
from tests.helpers.variants import adopt, branch
from tests.workflow import accept


@pytest.fixture
def drive(client, tmp_path) -> Path:
    folder = tmp_path / "drive"
    assert save(client, folder).status_code == 200
    return folder


@pytest.fixture
def slug(client, project, claude, drive) -> str:
    """Chapter 1 is written and waits for its approval."""
    write_book(project["slug"], ["Mara am Leuchtturm."], approve=False)
    return project["slug"]


def save(client, folder: Path, enabled: bool = True):
    data = {"enabled": enabled, "folder": str(folder), "keep": 5}
    return client.put("/api/backup/settings", json=data)


def status(client, slug: str) -> dict:
    response = client.get(f"/api/projects/{slug}/backup-status")
    assert response.status_code == 200, response.text
    return response.json()


def failure(client, slug: str) -> dict | None:
    return status(client, slug)["failure"]


def fail(slug: str, drive: Path) -> None:
    """The drive is unplugged, and an approval wants its backup."""
    shutil.rmtree(drive)
    auto.auto_backup_safely(slug)


def tick() -> None:
    """The clock of Windows moves in steps of up to 16 ms: the next backup begins later."""
    time.sleep(0.03)


def test_an_approval_without_its_backup_is_told_until_one_works(client, slug, drive):
    assert status(client, slug) == {"failure": None, "running": False}
    shutil.rmtree(drive)
    assert accept(client, slug, 1).status_code == 200
    found = failure(client, slug)
    assert found.pop("at")
    assert found == {"code": "backup.folder_unreachable", "params": {"folder": str(drive)}}
    # One by hand that fails too changes nothing
    assert client.post(f"/api/projects/{slug}/backups").status_code == 409
    assert failure(client, slug)
    drive.mkdir()
    assert client.post(f"/api/projects/{slug}/backups").status_code == 201
    assert failure(client, slug) is None


def test_the_next_automatic_backup_ends_it(client, slug, drive):
    fail(slug, drive)
    drive.mkdir()
    auto.auto_backup_safely(slug)
    assert failure(client, slug) is None


def test_it_belongs_to_one_project(client, slug, drive):
    other = client.post("/api/projects", json={"title": "Anderes", "genre": "fantasy"}).json()
    fail(slug, drive)
    assert failure(client, other["slug"]) is None
    drive.mkdir()
    auto.create_backup(other["slug"])
    assert failure(client, slug)


def test_without_automatic_backups_there_is_nothing_to_tell(client, slug, drive):
    fail(slug, drive)
    save(client, drive, enabled=False)
    with hooks.approving(slug, 1):
        assert status(client, slug) == {"failure": None, "running": False}
    # Switched on again: there is still no backup of the last approval
    save(client, drive)
    assert failure(client, slug)


def test_a_failure_without_a_code_is_told_too(client, slug, monkeypatch):
    """Also one from before the backup itself, such as settings that cannot be read."""

    def broken(*args):
        raise RuntimeError("broken")

    with monkeypatch.context() as patch:
        patch.setattr(auto, "load_settings", broken)
        auto.auto_backup_safely(slug)
    assert failure(client, slug)["code"] == "unknown"


def test_the_page_knows_when_to_ask_again(client, slug, monkeypatch):
    """The backup follows the answer. From the approval on there is no moment without `running`,
    also for a page that is loaded meanwhile."""
    seen = []
    real = chapter_routes.pipeline.approve

    def look(*args, **kwargs):
        seen.append(status(client, slug)["running"])

    def approve(*args):
        look()
        real(*args)

    monkeypatch.setattr(chapter_routes.pipeline, "approve", approve)
    monkeypatch.setattr(chapter_routes.activity, "record", look)
    monkeypatch.setattr(chapter_routes, "auto_backup_safely", look)
    assert accept(client, slug, 1).status_code == 200
    # The check records an activity as well, before the approval
    assert seen == [False, True, True, True]
    assert status(client, slug)["running"] is False


def test_a_refused_approval_leaves_nothing_running(client, slug):
    assert client.post(f"/api/projects/{slug}/chapters/1/approve").status_code == 409
    assert status(client, slug)["running"] is False


def test_a_drive_that_does_not_answer_is_not_asked(client, slug, drive, monkeypatch):
    fail(slug, drive)

    def asked(*args, **kwargs):
        raise AssertionError("the page would wait for the drive")

    monkeypatch.setattr(reach, "is_folder", asked)
    assert failure(client, slug)


# --- The record itself ---------------------------------------------------------


def records() -> list[Path]:
    return list((get_settings().bookforge_data / "backup-failures").glob("*"))


def no_disk(monkeypatch) -> None:
    def full(*args):
        raise OSError(28, "disk full")

    monkeypatch.setattr(jsonfile, "write_model", full)


def test_a_record_that_cannot_be_written_is_told_all_the_same(client, slug, drive, monkeypatch):
    """A full drive stops the backup and its record alike."""
    with monkeypatch.context() as patch:
        no_disk(patch)
        fail(slug, drive)
    assert records() == [] and failure(client, slug)
    drive.mkdir()
    auto.create_backup(slug)
    assert failure(client, slug) is None


def test_a_record_that_cannot_be_deleted_is_not_told_any_more(client, slug, drive, monkeypatch):
    fail(slug, drive)
    drive.mkdir()
    real = Path.unlink

    def locked(path, *args, **kwargs):
        if path.parent.name == "backup-failures":
            raise PermissionError(13, "locked")
        return real(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", locked)
        record_pauses(patch)
        assert client.post(f"/api/projects/{slug}/backups").status_code == 201
    assert len(records()) == 1 and failure(client, slug) is None
    # A later failure is told again
    fail(slug, drive)
    assert failure(client, slug)


def test_a_damaged_record_stops_nothing(client, slug, drive):
    fail(slug, drive)
    [path] = records()
    path.write_bytes(bytes(40))
    assert failure(client, slug) is None


# --- Other projects, and the same one again -------------------------------------


def test_copies_and_restored_projects_bring_no_failure_along(client, slug, drive):
    name = auto.create_backup(slug).name
    fail(slug, drive)
    archive = _export(client, slug)
    copy = _upload(client, "/api/backup/import", archive, slug="kopie").json()["project"]["slug"]
    assert failure(client, copy) is None and failure(client, slug)
    # Its folder was deleted by hand, and it comes back from the archive
    shutil.rmtree(projects.project_dir(slug))
    assert _upload(client, "/api/backup/import", archive).status_code == 201
    assert failure(client, slug) is None
    assert name  # made before the failure: an older backup does not hide a later failure


def test_a_new_book_with_the_slug_of_a_former_one_has_no_failure(client, slug, drive):
    fail(slug, drive)
    shutil.rmtree(projects.project_dir(slug))
    data = {"title": "Neu", "genre": "fantasy", "slug": slug}
    assert client.post("/api/projects", json=data).json()["slug"] == slug
    assert failure(client, slug) is None


def test_adopting_a_variant_ends_it(client, project, claude, drive):
    """Both versions are backed up before. The record must not count as a change meanwhile."""
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    variant = branch(client, slug, 2)
    fail(slug, drive)
    auto.auto_backup_safely(variant)
    assert failure(client, slug) and failure(client, variant)
    drive.mkdir()
    adopt(client, variant)
    assert failure(client, slug) is None and records() == []


def test_a_project_that_went_meanwhile_leaves_no_record(client, slug, drive):
    shutil.rmtree(projects.project_dir(slug))
    auto.auto_backup_safely(slug)
    assert records() == []


def test_the_failure_is_there_once_nothing_runs_any_more(client, slug, drive, monkeypatch):
    """The page stops asking then. Here the last step ends while the page is being answered."""
    shutil.rmtree(drive)

    def ends(slug):
        auto.auto_backup_safely(slug)
        return []

    monkeypatch.setattr(hooks, "following", ends)
    now = status(client, slug)
    assert now["failure"] and not now["running"]


def test_a_backup_begun_before_an_approval_does_not_end_its_failure(
    client, slug, drive, monkeypatch
):
    """The approved chapter is not in the backup that works, only in the one that failed."""
    real = auto._info

    def late(*args):
        monkeypatch.setattr(auto, "_info", real)
        tick()
        with monkeypatch.context() as patch:
            patch.setattr(auto, "_reachable", lambda *args: False)
            auto.auto_backup_safely(slug)
        return real(*args)

    monkeypatch.setattr(auto, "_info", late)
    auto.create_backup(slug)
    assert failure(client, slug)
    tick()
    auto.create_backup(slug)
    assert failure(client, slug) is None


def test_a_failure_that_comes_late_is_not_told_if_a_newer_backup_worked(
    client, slug, drive, monkeypatch
):
    """The approval waited for a drive that does not answer; meanwhile one by hand worked."""
    real = auto.create_backup

    def late(*args):
        tick()
        real(slug)
        raise conflict("backup.folder_unreachable", folder="E:")

    with monkeypatch.context() as patch:
        patch.setattr(auto, "create_backup", late)
        auto.auto_backup_safely(slug)
    assert failure(client, slug) is None
    tick()
    before = datetime.now(UTC)
    fail(slug, drive)
    assert datetime.fromisoformat(failure(client, slug)["at"]) >= before


def test_a_clock_that_was_ahead_does_not_keep_the_failure(client, slug, drive, monkeypatch):
    fail(slug, drive)
    [path] = records()
    data = json.loads(path.read_text("utf-8")) | {"at": "2999-01-01T00:00:00Z"}
    path.write_text(json.dumps(data), "utf-8")
    drive.mkdir()
    auto.create_backup(slug)
    assert failure(client, slug) is None


def test_the_note_says_when_the_backup_began(client, slug, monkeypatch):
    begun = []

    def broken(*args):
        begun.append(datetime.now(UTC))
        tick()
        raise RuntimeError("broken")

    monkeypatch.setattr(auto, "create_backup", broken)
    auto.auto_backup_safely(slug)
    assert datetime.fromisoformat(failure(client, slug)["at"]) <= begun[0]
