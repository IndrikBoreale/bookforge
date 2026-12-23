"""Which backups go when a new one is written: only manual and automatic ones, counted apart.
The backups made before a restore, an adoption or a discard are the only way back and stay."""

import shutil
from pathlib import Path

import pytest

from app.backup import auto
from app.backup.models import BackupSettings
from app.chapters import store as chapters
from app.projects import store as projects
from tests.helpers.series import write_book
from tests.helpers.variants import adopt, branch

KEEP = 2


@pytest.fixture(autouse=True)
def folder(client, tmp_path) -> Path:
    """The backup folder, proven to be a temporary one before anything is deleted there."""
    auto.save_settings(BackupSettings(keep=KEEP))
    root = auto.backup_root()
    assert root.resolve().is_relative_to(tmp_path.resolve())
    return root


@pytest.fixture
def book(client, project) -> str:
    write_book(project["slug"], ["Eins.", "Zwei."])
    return project["slug"]


@pytest.fixture
def variant(client, book) -> str:
    slug = branch(client, book, 2)
    chapters.add_version(slug, 2, "Eigene Wendung.", "generated")
    chapters.mark_approved(slug, 2, "Neu 2")
    return slug


def back_up(client, slug: str, reason: str) -> str:
    """A backup the way the app makes it: by the button, or after an approval."""
    if reason == "manual":
        response = client.post(f"/api/projects/{slug}/backups")
        assert response.status_code == 201, response.text
        return response.json()["name"]
    before = names(slug)
    auto.auto_backup_safely(slug)
    (new,) = names(slug) - before
    return new


def three_of_each(client, slug: str) -> None:
    for reason in ("auto", "manual"):
        for _ in range(3):
            back_up(client, slug, reason)


def names(slug: str) -> set[str]:
    return {path.name for path in (auto.backup_root() / slug).glob("*")}


def reasons(slug: str) -> list[str]:
    return sorted(auto.NAME_RE.fullmatch(name)["reason"] for name in names(slug))


def restore(client, slug: str, name: str, mode: str = "replace") -> dict:
    response = client.post(f"/api/projects/{slug}/backups/{name}/restore", json={"mode": mode})
    assert response.status_code == 200, response.text
    return response.json()


def bring_back(client, path: str) -> None:
    """The way back to a project that is gone: import its backup file."""
    with open(path, "rb") as file:
        response = client.post("/api/backup/import", files={"file": file})
    assert response.status_code == 201, response.text


def test_the_backup_before_a_restore_stays(client, book):
    older = back_up(client, book, "manual")
    chapters.reopen(book, 2)
    chapters.add_version(book, 2, "Nur hier.", "manual")
    safety = restore(client, book, older)["safety_backup"]
    assert chapters.current_content(book, 2) == "Zwei."

    three_of_each(client, book)
    assert safety in names(book)
    restore(client, book, safety)
    assert chapters.current_content(book, 2) == "Nur hier."


def test_both_backups_before_an_adoption_stay(client, book, variant):
    ours, theirs = (Path(path) for path in adopt(client, variant)["backups"])
    assert chapters.current_content(book, 2) == "Eigene Wendung."
    assert projects.stored(variant) is None

    three_of_each(client, book)
    assert ours.name in names(book)
    restore(client, book, ours.name)
    assert chapters.current_content(book, 2) == "Zwei."

    # The variant is gone, so its folder only gets new backups once it is back
    bring_back(client, str(theirs))
    three_of_each(client, variant)
    assert theirs.name in names(variant)
    restore(client, variant, theirs.name)
    assert chapters.current_content(variant, 2) == "Eigene Wendung."


def test_the_backup_before_a_discard_stays(client, book, variant):
    response = client.post(f"/api/projects/{variant}/variants/discard")
    assert response.status_code == 200, response.text
    backup = Path(response.json()["backup"])

    data = {"title": "Anderes Buch", "genre": "fantasy", "slug": variant}
    assert client.post("/api/projects", json=data).status_code == 201
    three_of_each(client, variant)
    assert backup.name in names(variant)
    copy = restore(client, variant, backup.name, "copy")["project"]
    assert copy["variant_of"] == book
    assert chapters.current_content(copy["slug"], 2) == "Eigene Wendung."


@pytest.mark.parametrize(("first", "second"), [("auto", "manual"), ("manual", "auto")])
def test_manual_and_automatic_backups_are_counted_apart(client, book, first, second):
    made = {kind: [back_up(client, book, kind) for _ in range(3)] for kind in (first, second)}
    assert names(book) == {*made[first][-KEEP:], *made[second][-KEEP:]}


def test_safety_backups_do_not_use_up_the_number(client, book):
    kept = [back_up(client, book, "auto") for _ in range(KEEP)]
    restore(client, book, kept[0])
    restore(client, book, kept[0])
    back_up(client, book, "manual")
    back_up(client, book, "manual")
    assert reasons(book) == ["auto"] * 2 + ["manual"] * 2 + ["pre-restore"] * 2


@pytest.mark.parametrize("newest", ["auto", "pre-restore"])
def test_a_folder_of_an_older_version_loses_only_old_automatic_backups(client, book, newest):
    folder = auto.backup_root() / book
    source = folder / back_up(client, book, "manual")

    def older(day: int, reason: str, slug: str = book) -> str:
        name = f"{slug}_202601{day:02}-120000-000000_{reason}{auto.SUFFIX}"
        shutil.copyfile(source, folder / name)
        return name

    kinds = ["auto", "manual", "pre-restore", "pre-adopt", "pre-discard"]
    old = {kind: [older(3 * n + i, kind) for n in range(1, 4)] for i, kind in enumerate(kinds)}
    # The newest older one is what the version before would have kept
    last = older(28, newest)
    # Reasons this version does not know, another book's backup, and files of the author
    older(1, "pre-something")
    older(2, "weekly")
    older(1, "auto", slug="anderes-buch")
    for name in ("notizen.txt", f"{book}{auto.SUFFIX}", f"{book}_auto{auto.SUFFIX}"):
        (folder / name).write_text("x", "utf-8")
    (folder / f"{book}_20260101-120000-000000_auto").mkdir()
    before = names(book)

    new = back_up(client, book, "auto")
    gone = old["auto"] if newest == "auto" else old["auto"][:-1]
    assert names(book) == before - set(gone) | {new}
    assert last in names(book)
