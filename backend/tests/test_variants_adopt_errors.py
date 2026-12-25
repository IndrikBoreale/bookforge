"""Adopting a plot variant (M31): when it is refused, and that an error at any stage leaves
either the original as it was or the adopted state whole."""

import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from app import jsonfile
from app.backup import archive, auto
from app.backup.models import BackupSettings
from app.chapters import store as chapters
from app.editor_import import service as editor_import
from app.editor_import.models import ChapterImport, EditorImport
from app.generation import pipeline
from app.jobs import runner
from app.projects import store as projects
from app.variants import adopt as adopting
from app.variants import combine, discard, merge, ranges, transfer
from tests.helpers import threads
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, adopt, branch, dump, files, preview, rows


@pytest.fixture
def book(client, project):
    write_book(project["slug"], ["Eins.", "Zwei.", "Drei."])
    return project["slug"]


@pytest.fixture
def variant(client, book):
    slug = branch(client, book, 3)
    chapters.add_version(slug, 3, "Eigene Wendung.", "generated")
    return slug


def state(*slugs: str) -> list:
    return [(dump(s), files(s)) for s in slugs]


def staging() -> list[Path]:
    return list((projects.projects_root().parent / ".restore").iterdir())


def refused(client, slug: str, code: str) -> dict:
    """By the preview as well, and without a backup."""
    params = preview(client, slug, code)
    assert adopt(client, slug, code) == params
    assert not auto.backup_root().exists() or not list(auto.backup_root().rglob("*pre-adopt*"))
    return params


@pytest.mark.parametrize("where", ["book", "variant"])
def test_waits_for_running_work(client, book, variant, where, monkeypatch):
    slug = {"book": book, "variant": variant}[where]
    pending = threads.hold(monkeypatch)
    runner.start("scene_plans", slug, 1, "beats", lambda job: None)
    title = projects.get_project(slug).title
    assert refused(client, variant, "variants.job_running") == {"title": title}
    pending[0]()
    with pipeline.BUSY.guard((slug, 3), "chapter.busy"):
        refused(client, variant, "variants.job_running")
    adopt(client, variant)


@pytest.mark.parametrize("where", ["book", "variant"])
def test_waits_for_an_editor_import(client, book, variant, where):
    slug = {"book": book, "variant": variant}[where]
    item = ChapterImport(chapter=3, title="T3", status="pending")
    doc = EditorImport(
        filename="a.docx",
        imported_at=datetime.now(UTC),
        chapters=[item],
        tracked=True,
        comments=0,
    )
    editor_import.store.save(slug, doc)
    title = projects.get_project(slug).title
    assert refused(client, variant, "variants.editor_import_pending") == {"title": title}
    item.status = "applied"
    editor_import.store.save(slug, doc)
    adopt(client, variant)
    assert "editor_import.json" not in files(book)


def test_needs_every_shared_chapter_approved_in_the_original(client, book, variant):
    # Reopened without a change: no reason for an update, but not finished either
    chapters.unlock_for_fix(book, 1)
    assert refused(client, variant, "variants.shared_open") == {"numbers": "1"}
    chapters.mark_approved(book, 1, "S")
    for number in (3, 2):
        chapters.reopen(book, number)
        chapters.delete_chapter(book, number)
    assert refused(client, variant, "variants.shared_open") == {"numbers": "2"}


def test_needs_a_variant_and_its_original(client, book, variant):
    refused(client, book, "variants.no_variant")
    shutil.rmtree(projects.project_dir(book))
    assert refused(client, variant, "variants.original_missing") == {"slug": book}


def test_no_backup_inside_one_of_the_folders(client, book, variant):
    for slug in (book, variant):
        folder = projects.project_dir(slug) / "backups"
        auto.save_settings(BackupSettings(folder=str(folder)))
        adopt(client, variant, "backup.folder_invalid")
    assert projects.stored(variant)


@pytest.mark.parametrize("failing", [1, 2])
@pytest.mark.parametrize("error", [OSError, RuntimeError])
def test_a_failed_backup_changes_nothing(client, book, variant, failing, error, monkeypatch):
    before, calls, real = state(book, variant), [], archive.write_archive

    def fail(*args):
        calls.append(args)
        if len(calls) == failing:
            raise error
        return real(*args)

    monkeypatch.setattr(archive, "write_archive", fail)
    if error is OSError:
        adopt(client, variant, "backup.folder_invalid")
    else:
        with pytest.raises(error):
            adopt(client, variant)
    assert len(calls) == failing and state(book, variant) == before


STAGES = [
    (adopting, "_snapshot_db"),
    (merge, "merge_bible"),
    (transfer, "copy_chapters"),
    (transfer, "copy_findings"),
    (ranges, "assign"),
    (transfer, "copy_files"),
    (combine, "_merge_doc"),
    (jsonfile, "write_yaml"),
]


@pytest.mark.parametrize(("module", "step"), STAGES, ids=[step for _, step in STAGES])
def test_an_error_while_merging_changes_nothing(client, book, variant, module, step, monkeypatch):
    before, real = state(book, variant), getattr(module, step)

    def fail(*args, **kwargs):
        real(*args, **kwargs)
        raise RuntimeError("stopped")

    monkeypatch.setattr(module, step, fail)
    with pytest.raises(RuntimeError, match="stopped"):
        adopt(client, variant)
    assert state(book, variant) == before and staging() == []
    monkeypatch.setattr(module, step, real)
    adopt(client, variant)
    assert chapters.current_content(book, 3) == "Eigene Wendung."


def fail_move(monkeypatch, *failing: int) -> None:
    """Folder moves are the only calls of `jsonfile.retry` counted here."""
    real, calls = jsonfile.retry, []

    def retry(action):
        if "folder.replace" not in "".join(action.__code__.co_names) and not {
            "folder",
            "staging",
        } & {*action.__code__.co_freevars}:
            return real(action)
        calls.append(action)
        if len(calls) in failing:
            raise PermissionError
        return real(action)

    monkeypatch.setattr(jsonfile, "retry", retry)


@pytest.mark.parametrize("move", [1, 2])
def test_an_original_in_use_stays_whole(client, book, variant, move, monkeypatch):
    before = state(book, variant)
    fail_move(monkeypatch, move)
    title = projects.get_project(book).title
    assert adopt(client, variant, "variants.original_in_use") == {"title": title}
    assert state(book, variant) == before and staging() == []


def test_a_variant_in_use_is_kept_after_adopting(client, book, variant, monkeypatch):
    fail_move(monkeypatch, 3)
    assert adopt(client, variant)["variant_kept"] is True
    monkeypatch.undo()


def test_an_error_after_the_swap_keeps_the_adopted_state(client, book, variant, monkeypatch):
    """As if BookForge were stopped there: adopting again finishes the work."""
    real = discard.delete

    def fail(project):
        raise RuntimeError("stopped")

    monkeypatch.setattr(discard, "delete", fail)
    with pytest.raises(RuntimeError, match="stopped"):
        adopt(client, variant)
    assert chapters.current_content(book, 3) == "Eigene Wendung."
    adopted = dump(book)
    monkeypatch.setattr(discard, "delete", real)
    # Both versions go on without giving out the same ID
    row = {"chapter": 3, "version": 9, "kind": "manual", "content": "x"}
    ids = [add_rows(slug, "chapter_versions", row)[0] for slug in (book, variant)]
    assert ids[0] != ids[1]
    for slug in (book, variant):
        rows(slug, "DELETE FROM chapter_versions WHERE version = 9")
    adopt(client, variant)
    tables = [line for line in dump(book) if "sqlite_sequence" not in line]
    assert tables == [line for line in adopted if "sqlite_sequence" not in line]
    assert projects.stored(variant) is None


def test_a_change_meanwhile_is_not_lost(client, book, variant, monkeypatch):
    real = combine.files

    def edited(*args):
        real(*args)
        chapters.reopen(book, 3)

    monkeypatch.setattr(combine, "files", edited)
    adopt(client, variant, "variants.changed_meanwhile")
    assert chapters.get_chapter(book, 3).status == "review_pending"
    assert chapters.current_content(book, 3) == "Drei." and projects.stored(variant)


def test_a_stop_during_the_swap_is_repaired_at_the_next_start(client, book):
    before, folder = state(book), projects.project_dir(book)
    root = folder.parent.parent / ".restore"
    root.mkdir(exist_ok=True)
    folder.replace(root / f"{adopting.REPLACED}{book}.1")
    adopting.recover()
    assert state(book) == before and staging() == []
    # Already replaced: only the leftover goes
    shutil.copytree(folder, root / f"{adopting.REPLACED}{book}.2")
    adopting.recover()
    assert state(book) == before and staging() == []


@pytest.mark.parametrize("deleted", ["original", "variant"])
def test_nothing_is_replaced_once_a_backup_is_deleted(client, book, variant, monkeypatch, deleted):
    """The author can delete a backup in another window while the new state is built (#388)."""
    real, slug = combine.files, book if deleted == "original" else variant

    def without_backup(*args):
        real(*args)
        (backup,) = [b for b in auto.list_backups(slug) if b.reason == "pre-adopt"]
        auto.delete_backup(slug, backup.name)

    before = dump(book), dump(variant)
    monkeypatch.setattr(combine, "files", without_backup)
    adopt(client, variant, "variants.backup_gone")
    assert (dump(book), dump(variant)) == before
