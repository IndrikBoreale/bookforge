"""Discarding a plot variant (M31): only after a backup, and only the variant."""

import shutil
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import jsonfile
from app.backup import archive, auto
from app.backup.models import BackupSettings
from app.chapters import store as chapters
from app.costs import tracker
from app.errors import AppError
from app.generation import pipeline
from app.jobs import registry, runner
from app.projects import store as projects
from tests.helpers import series as series_helpers
from tests.helpers import threads
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, branch, dump, files, series_dump

series = series_helpers.series


@pytest.fixture
def book(client, project):
    write_book(project["slug"], ["Eins.", "Zwei."])
    return project["slug"]


@pytest.fixture
def variant(client, book):
    slug = branch(client, book, 2)
    chapters.add_version(slug, 2, "Eigene Wendung.", "generated")
    return slug


def discard(client, slug: str, code: str | None = None) -> dict:
    response = client.post(f"/api/projects/{slug}/variants/discard")
    if code is None:
        assert response.status_code == 200, response.text
        return response.json()
    assert response.json()["detail"]["code"] == code
    return response.json()["detail"]["params"]


def staging() -> list[Path]:
    return list((projects.projects_root().parent / ".restore").iterdir())


def test_deletes_the_variant_after_a_backup(client, series, project):
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    made, other = branch(client, slug, 2), branch(client, slug, 2, "Zweite")
    chapters.add_version(made, 2, "Eigene Wendung.", "generated")
    ctx = tracker.UsageContext(project=made, chapter=2, action="draft")
    cost = tracker.record("claude-opus-4-8", {"input_tokens": 1000, "output_tokens": 10}, ctx=ctx)
    kept = [(dump(s), files(s)) for s in (slug, other)]
    before = series_dump(series["slug"])

    answer = discard(client, made)
    assert (answer["title"], answer["original"]) == ("Mara flieht", slug)
    assert not (projects.projects_root() / made).exists() and staging() == []
    assert [(dump(s), files(s)) for s in (slug, other)] == kept
    assert series_dump(series["slug"]) == before
    overview = client.get(f"/api/projects/{slug}/variants").json()
    assert [v["slug"] for v in overview["variants"]] == [other]
    # Its costs stay with the original, its slug is not given out again
    assert tracker.project_usage(slug).variants[0].cost_usd == pytest.approx(cost)
    assert branch(client, slug, 2) not in (made, other)

    # The backup is a complete variant
    backup = Path(answer["backup"])
    assert backup.name.endswith("_pre-discard.bookforge.zip")
    assert archive.read_manifest(backup).reason == "pre-discard"
    with backup.open("rb") as file:
        restored = client.post("/api/backup/import", files={"file": file})
    assert restored.status_code == 201, restored.text
    assert restored.json()["project"]["variant_of"] == slug
    assert chapters.current_content(made, 2) == "Eigene Wendung."


def test_keeps_every_older_backup(client, variant):
    auto.save_settings(BackupSettings(keep=1))
    auto.create_backup(variant)
    discard(client, variant)
    assert len(list((auto.backup_root() / variant).iterdir())) == 2


def test_never_deletes_a_book(client, book, variant):
    discard(client, book, "variants.no_variant")
    discard(client, "gibt-es-nicht", "project.not_found")
    assert projects.stored(book) and projects.stored(variant)


@pytest.mark.parametrize("error", [OSError, RuntimeError, zipfile.BadZipFile])
def test_a_failed_backup_deletes_nothing(client, variant, error, monkeypatch):
    before = (dump(variant), files(variant))

    def fail(*args):
        raise error

    monkeypatch.setattr(archive, "write_archive", fail)
    if error is OSError:
        discard(client, variant, "backup.folder_invalid")
    else:
        with pytest.raises(error):
            discard(client, variant)
    assert (dump(variant), files(variant)) == before


def test_no_backup_inside_the_folder_to_delete(client, variant):
    folder = projects.project_dir(variant) / "backups"
    auto.save_settings(BackupSettings(folder=str(folder)))
    discard(client, variant, "backup.folder_invalid")
    assert projects.stored(variant)


def test_a_folder_in_use_stays_whole(client, variant, monkeypatch):
    before = (dump(variant), files(variant))

    folder, replace = projects.project_dir(variant), Path.replace

    def locked(self, target):
        if self == folder:  # Only the move of this folder fails, other files work as usual
            raise PermissionError
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", locked)
    monkeypatch.setattr(jsonfile, "time", SimpleNamespace(sleep=lambda _seconds: None))
    assert discard(client, variant, "variants.in_use") == {"title": "Mara flieht"}
    monkeypatch.undo()
    assert (dump(variant), files(variant)) == before


def test_waits_for_its_own_work_only(client, book, variant, monkeypatch):
    pending = threads.hold(monkeypatch)
    runner.start("scene_plans", variant, 1, "beats", lambda job: None)
    assert discard(client, variant, "variants.job_running") == {"title": "Mara flieht"}
    pending[0]()
    with pipeline.BUSY.guard((variant, 2), "chapter.busy"):
        discard(client, variant, "variants.job_running")
    runner.start("scene_plans", book, 1, "beats", lambda job: None)
    discard(client, variant)
    pending[1]()  # running jobs are remembered across tests


def test_a_batch_that_still_runs_counts(client, variant):
    add_rows(variant, "autofix_jobs", {"batch_id": "b", "status": "in_progress"})
    discard(client, variant, "variants.job_running")


def test_an_unknown_job_state_deletes_nothing(client, variant, monkeypatch):
    def fail(project):
        raise AppError(500, "unknown")

    kind = registry.Kind("autofix", fail, link=lambda slug, entry: "")
    monkeypatch.setitem(registry._kinds, "autofix", kind)
    discard(client, variant, "unknown")
    assert projects.stored(variant)


def test_works_without_the_original(client, book, variant):
    shutil.rmtree(projects.project_dir(book))
    assert discard(client, variant)["original"] == book
    assert projects.stored(variant) is None
