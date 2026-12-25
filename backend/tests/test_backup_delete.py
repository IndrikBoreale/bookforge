"""Deleting a single backup by hand (#388): only the named one goes, everything else stays."""

import shutil
import threading
from pathlib import Path

import pytest

from app.backup import auto
from app.errors import AppError
from app.projects import store as projects
from tests.helpers.series import write_book


@pytest.fixture(autouse=True)
def root(client, tmp_path) -> Path:
    """The backup folder, proven to be a temporary one before anything is deleted there."""
    folder = auto.backup_root()
    assert folder.resolve().is_relative_to(tmp_path.resolve())
    return folder


@pytest.fixture
def book(client, project) -> str:
    write_book(project["slug"], ["Eins."])
    return project["slug"]


def files(root: Path) -> set[str]:
    return {path.relative_to(root).as_posix() for path in root.rglob("*")}


def back_up(slug: str, reason="manual") -> str:
    return auto.create_backup(slug, reason, prune=False).name


def delete(client, slug: str, name: str):
    return client.delete(f"/api/projects/{slug}/backups/{name}")


def refused(response, status: int, code: str) -> dict:
    assert response.status_code == status, response.text
    assert response.json()["detail"]["code"] == code
    return response.json()["detail"]["params"]


@pytest.mark.parametrize("reason", ["manual", "auto", "pre-restore", "pre-discard", "pre-adopt"])
def test_only_the_named_backup_goes(client, book, root, reason):
    name = back_up(book, reason)
    others = [back_up(book, kind) for kind in ("manual", "auto", reason)]
    folder = root / book
    # Files of the author, unknown reasons, and the same name in the folder of another project
    for foreign in ("notizen.txt", f"{name}.bak", name.replace(reason, "weekly")):
        (folder / foreign).write_text("x", "utf-8")
    (root / "anderes-buch").mkdir()
    shutil.copyfile(folder / name, root / "anderes-buch" / name)
    shutil.copyfile(folder / name, root / name)
    before = files(root)

    assert delete(client, book, name).status_code == 204
    assert files(root) == before - {f"{book}/{name}"}
    listed = [b["name"] for b in client.get(f"/api/projects/{book}/backups").json()]
    assert listed == others[::-1]


def test_a_backup_of_another_project_stays(client, book, root):
    other = client.post("/api/projects", json={"title": "Zweites", "genre": "fantasy"}).json()
    name = back_up(other["slug"])
    back_up(book)
    before = files(root)
    refused(delete(client, book, name), 404, "backup.not_found")
    # Not even where the author has put it into the folder of this project
    shutil.copyfile(root / other["slug"] / name, root / book / name)
    refused(delete(client, book, name), 404, "backup.not_found")
    assert files(root) == before | {f"{book}/{name}"}


def test_names_that_are_no_backup_are_refused(client, book, root):
    name = back_up(book)
    outside = root.parent / name
    shutil.copyfile(root / book / name, outside)
    (root / book / "notizen.txt").write_text("x", "utf-8")
    directory = f"{book}_20260101-120000-000000_auto{auto.SUFFIX}"
    (root / book / directory).mkdir()
    before = files(root)
    bad = ["", ".", "..", "notizen.txt", directory, f"../{name}", f"../../{name}", f"..\\{name}"]
    bad += [f"{book}/{name}", str(outside), f"{name}/", f"{name}.", f"{name} ", f"{name}\n"]
    bad += [f"{name}:x", f"./{name}", "*", name.replace("manual", "*"), f"{name}\0"]
    for wrong in bad:
        with pytest.raises(AppError) as error:
            auto.delete_backup(book, wrong)
        assert error.value.detail["code"] == "backup.not_found", wrong
    for wrong in (f"..%2F{name}", f"..%5C{name}", f"..%2F..%2F{name}", "%2E%2E", "notizen.txt"):
        assert delete(client, book, wrong).status_code in (404, 405), wrong
    assert files(root) == before
    assert outside.is_file()


@pytest.mark.parametrize("slug", ["..", ".", "", "a/b", "Nicht-Gut"])
def test_a_folder_outside_the_backups_is_refused(client, book, root, slug):
    name = back_up(book)
    with pytest.raises(AppError):
        auto.delete_backup(slug, name)
    assert (root / book / name).is_file()


def test_the_backups_of_a_project_that_is_gone_stay(client, book, root):
    name = back_up(book)
    shutil.rmtree(projects.project_dir(book))
    refused(delete(client, book, name), 404, "project.not_found")
    assert (root / book / name).is_file()


def test_a_backup_that_is_already_gone(client, book, root, monkeypatch):
    name = back_up(book)
    other = back_up(book)
    (root / book / name).unlink()
    assert refused(delete(client, book, name), 404, "backup.not_found") == {"name": name}

    # Another program deletes it at the last moment
    def gone(path: Path, missing_ok: bool = False) -> None:
        raise FileNotFoundError(path)

    monkeypatch.setattr(Path, "unlink", gone)
    refused(delete(client, book, other), 404, "backup.not_found")


def test_a_locked_backup_stays_and_says_so(client, book, root, monkeypatch):
    name = back_up(book)
    before = files(root)
    real, tries = Path.unlink, []

    def locked(path: Path, missing_ok: bool = False) -> None:
        tries.append(path.name)
        raise PermissionError(13, "in use", str(path))

    monkeypatch.setattr(Path, "unlink", locked)
    assert refused(delete(client, book, name), 409, "backup.not_deleted") == {"name": name}
    assert files(root) == before
    assert len(client.get(f"/api/projects/{book}/backups").json()) == 1

    # A sync program that has it open for a moment only is waited for
    def soon(path: Path, missing_ok: bool = False) -> None:
        if len(tries) < 3:
            locked(path)
        real(path, missing_ok=missing_ok)

    tries.clear()
    monkeypatch.setattr(Path, "unlink", soon)
    assert delete(client, book, name).status_code == 204
    assert files(root) == before - {f"{book}/{name}"}


def test_deleting_waits_while_a_backup_is_written(client, book, root):
    name = back_up(book)
    worker = threading.Thread(target=auto.delete_backup, args=(book, name))
    with auto._lock:
        worker.start()
        worker.join(0.2)
        assert (root / book / name).is_file()
    worker.join(10)
    assert not (root / book / name).exists()


def test_the_folder_stays_after_the_last_backup(client, book, root):
    """An empty folder keeps the name of the project like a full one, so deleting backups neither
    frees nor blocks a name (see `has_folder`)."""
    assert delete(client, book, back_up(book)).status_code == 204
    assert files(root) == {book}
    assert client.get(f"/api/projects/{book}/backups").json() == []
    assert delete(client, book, back_up(book, "auto")).status_code == 204

    title = projects.get_project(book).title
    shutil.rmtree(projects.project_dir(book))
    new = client.post("/api/projects", json={"title": title, "genre": "fantasy"}).json()
    assert new["slug"] == f"{book}-2"
