"""An interrupted write leaves the previous file as it was, and a file that is locked for a
moment is neither missing nor empty (#411). The same for scripts: test_jsonfile.py."""

import logging

import pytest

from app import jsonfile
from app.book_import import service as book_import
from app.chapters import store as chapters
from app.costs import pricing
from app.learning import exemplars
from app.library import store as library
from app.prefill.models import PrefillSource
from app.projects import store as projects
from app.retrain import versions
from app.sync import git, importer, layout
from app.variants import transfer
from tests.fixtures import DE_PARAGRAPHS, long_text
from tests.helpers.files import break_off_writes, lock_reads, record_pauses
from tests.helpers.series import write_book


@pytest.fixture
def book(client, project) -> str:
    write_book(project["slug"], ["Alt eins.", "Alt zwei."])
    return project["slug"]


# --- Chapters and variants ----------------------------------------------------------------


def test_putting_chapters_back_goes_on_after_a_file_that_cannot_be_written(book, monkeypatch):
    """The other files come back, no file is half, and the first error is the one reported."""
    folder = projects.project_dir(book)
    [one] = (folder / "chapters").glob("01-*.md")
    [two] = (folder / "chapters").glob("02-*.md")
    old = {one: one.read_bytes(), two: two.read_bytes()}
    extra = folder / "chapters" / "01-neu.md"
    with (
        pytest.raises(RuntimeError, match="stopped"),
        transfer.files_kept_on_error(folder, [1, 2]),
    ):
        for path in old:
            path.write_text("Neu", "utf-8")
        extra.write_text("Neu", "utf-8")
        break_off_writes(monkeypatch, "Alt eins")
        raise RuntimeError("stopped")
    assert one.read_text("utf-8") == "Neu" and two.read_bytes() == old[two]
    assert sorted((folder / "chapters").iterdir()) == [one, two]


def test_approving_again_keeps_the_former_copy(book, monkeypatch):
    [path] = (projects.project_dir(book) / "chapters").glob("02-*.md")
    before = path.read_bytes()
    with chapters.connect(book) as conn:
        conn.execute("UPDATE chapter_versions SET content = 'Ein neuer Text' WHERE chapter = 2")
    break_off_writes(monkeypatch, "neuer Text")
    with pytest.raises(OSError, match="disk full"):
        chapters.mark_approved(book, 2, "S")
    assert path.read_bytes() == before
    assert len(list(path.parent.iterdir())) == 2


def test_a_new_title_leaves_one_copy(book):
    with chapters.connect(book) as conn:
        conn.execute("UPDATE chapters SET title = 'Anders' WHERE number = 2")
    chapters.mark_approved(book, 2, "S")
    names = [p.name for p in (projects.project_dir(book) / "chapters").glob("02*")]
    assert names == ["02-anders.md"]


def test_a_variant_copies_no_leftover_and_waits_for_a_locked_script(client, book, monkeypatch):
    script = projects.project_dir(book) / "script"
    (script / "idee.md").write_text("Idee", "utf-8")
    (script / "idee.md.x1.tmp").write_text("Id", "utf-8")
    pauses, real, calls = record_pauses(monkeypatch), jsonfile.shutil.copy2, []

    def copy2(source, target, **kwargs):
        calls.append(source)
        if len(calls) == 1:
            raise PermissionError("locked")
        return real(source, target, **kwargs)

    monkeypatch.setattr(jsonfile.shutil, "copy2", copy2)
    data = {"title": "Mara flieht", "branch_from": 2}
    response = client.post(f"/api/projects/{book}/variants", json=data)
    assert response.status_code == 201, response.text
    copied = projects.project_dir(response.json()["slug"]) / "script"
    assert [p.name for p in copied.iterdir()] == ["idee.md"] and len(pauses) == 1


# --- Library and sync ---------------------------------------------------------------------


@pytest.fixture
def item(client) -> int:
    return library.add_item("eigen.txt", long_text(DE_PARAGRAPHS).encode(), "own").id


def test_a_pulled_text_keeps_the_former_one(item, monkeypatch):
    before = library.read_text(item)
    break_off_writes(monkeypatch, "Neu")
    with pytest.raises(OSError, match="disk full"):
        importer._write_text(item, "Neu und anders")
    assert library.read_text(item) == before


def test_style_examples_keep_the_former_text(book, monkeypatch):
    item = exemplars.refresh(book)
    before = library.read_text(item)
    chapters.unlock_for_fix(book, 2)
    chapters.add_version(book, 2, "Ein neuer Text", "manual")
    chapters.mark_approved(book, 2, "S")
    break_off_writes(monkeypatch, "neuer Text")
    with pytest.raises(OSError, match="disk full"):
        exemplars.refresh(book)
    assert library.read_text(item) == before


def test_a_library_text_is_read_while_it_is_replaced(item, monkeypatch):
    before = library.read_text(item)
    pauses = lock_reads(monkeypatch, library.TEXT_FILE, times=1)
    assert library.read_text(item) == before and len(pauses) == 1


def test_sync_files_have_fixed_line_ends_and_are_never_half(tmp_path, monkeypatch):
    path = tmp_path / "texts" / "a" / "text.md"
    layout.write_if_changed(path, "eins\nzwei\n")
    assert path.read_bytes() == b"eins\nzwei\n"
    break_off_writes(monkeypatch, "drei")
    with pytest.raises(OSError, match="disk full"):
        layout.write_if_changed(path, "eins\ndrei\n")
    assert path.read_bytes() == b"eins\nzwei\n"
    assert [p.name for p in path.parent.iterdir()] == ["text.md"]


@pytest.mark.skipif(git.shutil.which("git") is None, reason="git missing")
def test_a_leftover_is_not_committed(tmp_path):
    """BookForge was stopped in the middle of a write."""
    git.run(["init", "--quiet"], cwd=tmp_path)
    (tmp_path / "texts").mkdir()
    (tmp_path / "texts" / "text.md.x1.tmp").write_text("hal", "utf-8")
    assert git.changed_files(tmp_path) == 0
    (tmp_path / "texts" / "text.md").write_text("halb", "utf-8")
    assert git.changed_files(tmp_path) == 1
    assert git.run(["ls-files"], cwd=tmp_path).stdout.split() == ["texts/text.md"]


# --- Settings, state and sources ------------------------------------------------------------


def test_own_prices_survive_an_interrupted_save(client, monkeypatch):
    own = pricing.Pricing(batch_discount=0.25, models={})
    pricing.save_pricing(own)
    break_off_writes(monkeypatch, "0.75")
    with pytest.raises(OSError, match="disk full"):
        pricing.save_pricing(own.model_copy(update={"batch_discount": 0.75}))
    assert pricing.get_pricing().batch_discount == 0.25


def test_own_prices_are_read_while_they_are_saved(client, monkeypatch):
    pricing.save_pricing(pricing.Pricing(batch_discount=0.25, models={}))
    lock_reads(monkeypatch, "pricing.json", times=1)
    assert pricing.get_pricing().batch_discount == 0.25


def test_the_source_of_the_suggestions_is_written_whole(client, project, monkeypatch):
    """A half one would make every resumed import fail at its end."""
    source = PrefillSource(head="Für Lena", tail="Danke")
    book_import.store_source(project["slug"], source)
    break_off_writes(monkeypatch, "Neu")
    with pytest.raises(OSError, match="disk full"):
        book_import.store_source(project["slug"], PrefillSource(head="Neu"))
    assert book_import.load_source(project["slug"]) == source


@pytest.fixture
def model(client):
    folder = versions.model_dir("de", "fantasy")
    for number in range(1, 6):
        adapter = folder / "versions" / f"2026010{number}-000000"
        jsonfile.write_json(adapter / "bookforge.json", {"base_model": "b"})
    versions.activate("de", "fantasy", "20260101-000000")
    return folder


@pytest.mark.parametrize("name", ["current.json", "bookforge.json"])
def test_a_style_model_is_found_while_a_file_is_replaced(model, monkeypatch, name):
    lock_reads(monkeypatch, name, times=1)
    listing = versions.list_versions("de", "fantasy")
    assert listing.active == "20260101-000000" and len(listing.versions) == 5


def test_a_locked_pointer_never_costs_the_active_model(model, monkeypatch, caplog):
    """Unreadable is not missing: pruning would delete the version in use."""
    lock_reads(monkeypatch, "current.json", times=float("inf"))
    with caplog.at_level(logging.ERROR), pytest.raises(PermissionError):
        versions.prune("de", "fantasy")
    assert len(list((model / "versions").iterdir())) == 5
