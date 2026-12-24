"""Backups of a former book in the backup folder of a project (#395): a new project avoids such
a slug, and where the folder is shared already, no book deletes or replaces the other unasked."""

import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app.backup import auto
from app.backup.layout import PREFIX
from app.backup.models import BackupSettings
from app.chapters import store as chapters
from app.projects import store as projects
from tests.helpers import series as series_helpers
from tests.helpers.backup import _export, _replace_file, _rewrite, _upload
from tests.helpers.former_book import discard, take_over
from tests.helpers.series import write_book
from tests.helpers.variants import branch

series = series_helpers.series
KEEP = 2
OLD, NEW = "Mara flieht", "Anderes Buch"


@pytest.fixture(autouse=True)
def root(client, tmp_path) -> Path:
    """The backup folder, proven to be a temporary one before anything is deleted there."""
    auto.save_settings(BackupSettings(keep=KEEP))
    folder = auto.backup_root()
    assert folder.resolve().is_relative_to(tmp_path.resolve())
    return folder


@pytest.fixture
def variant(client, project) -> str:
    """A plot variant with three automatic and manual backups, KEEP of each left."""
    write_book(project["slug"], ["Eins.", "Zwei."])
    slug = branch(client, project["slug"], 2, OLD)
    chapters.add_version(slug, 2, "Eigene Wendung.", "generated")
    back_up(client, slug, 3)
    return slug


@pytest.fixture
def shared(client, variant) -> str:
    """A new book in the folder of the discarded variant."""
    discard(client, variant)
    return take_over(client, variant, NEW)


def back_up(client, slug: str, times: int) -> None:
    for _ in range(times):
        auto.auto_backup_safely(slug)
        response = client.post(f"/api/projects/{slug}/backups")
        assert response.status_code == 201, response.text


def names(slug: str) -> set[str]:
    return {path.name for path in (auto.backup_root() / slug).iterdir()}


def listed(client, slug: str) -> list[dict]:
    response = client.get(f"/api/projects/{slug}/backups")
    assert response.status_code == 200, response.text
    return response.json()


def restore(client, slug: str, name: str, **data):
    url = f"/api/projects/{slug}/backups/{name}/restore"
    return client.post(url, json={"mode": "replace", **data})


def create(client, **data) -> str:
    response = client.post("/api/projects", json={"genre": "fantasy", **data})
    assert response.status_code == 201, response.text
    return response.json()["slug"]


# --- New projects -------------------------------------------------------------------------


def test_a_new_project_avoids_the_slug_of_a_discarded_variant(client, variant):
    discard(client, variant)
    before = names(variant)
    slug = create(client, title=NEW, slug=variant)
    assert slug == f"{variant}-2"
    assert listed(client, slug) == []
    back_up(client, slug, 3)
    assert names(variant) == before


def test_a_new_project_avoids_the_slug_of_a_removed_book(client, project):
    slug = project["slug"]
    back_up(client, slug, 1)
    # Backups alone count too, whatever became of the project with the next number
    (auto.backup_root() / f"{slug}-2").mkdir()
    shutil.rmtree(projects.project_dir(slug))
    assert create(client, title=project["title"]) == f"{slug}-3"


def test_the_same_new_project_twice_is_refused(client):
    (auto.backup_root() / "dritter").mkdir(parents=True)
    data = {"title": "Dritter", "genre": "fantasy"}
    with ThreadPoolExecutor() as pool:
        made = list(pool.map(lambda _: client.post("/api/projects", json=data), range(4)))
    assert sorted(r.status_code for r in made) == [201, 409, 409, 409]
    assert [p.slug for p in projects.list_projects()] == ["dritter-2"]
    refused = next(r for r in made if r.status_code == 409).json()["detail"]
    assert refused == {"code": "project.slug_taken", "params": {"slug": "dritter-2"}}
    # Another title with the same slug is another book
    assert create(client, title="Dritter!") == "dritter-3"


def test_a_new_project_never_becomes_a_missing_volume(client, series):
    first, slug = series["volumes"][0], series["slug"]
    second = client.post(f"/api/series/{slug}/volumes/next", json={"title": "Nebel 2"}).json()
    shutil.rmtree(projects.project_dir(second["slug"]))
    (auto.backup_root() / "nebel").mkdir(parents=True)
    # Neither by its number nor by its title
    made = [create(client, title="Nebel"), create(client, title="Nebel 2")]
    assert made == ["nebel-3", "nebel-2-2"]
    assert [projects.get_project(s).series for s in [first, *made]] == [slug, None, None]


def test_a_slug_at_full_length_stays_valid(client):
    slug = "a" * 63
    (auto.backup_root() / slug).mkdir(parents=True)
    assert create(client, title=NEW, slug=slug) == f"{'a' * 58}-2"


def test_an_unreadable_backup_folder_stops_no_new_project(client, monkeypatch):
    def fail(*_):
        raise OSError("network drive gone")

    monkeypatch.setattr(auto, "backup_root", fail)
    assert create(client, title=NEW) == "anderes-buch"


def test_a_copy_avoids_the_folder_of_a_former_copy(client, variant):
    name = listed(client, variant)[0]["name"]
    copies = []
    for _ in range(2):
        response = restore(client, variant, name, mode="copy")
        assert response.status_code == 200, response.text
        copies.append(response.json()["project"]["slug"])
        discard(client, copies[-1])
    assert copies == [f"{variant}-2", f"{variant}-3"]


# --- A folder two books share -------------------------------------------------------------


def test_the_list_names_the_book_of_each_backup(client, shared):
    back_up(client, shared, 1)
    found = [(b["title"], b["other_book"]) for b in listed(client, shared)]
    # The former book left two of each kind and the one before discarding
    assert found == [(NEW, False)] * 2 + [(OLD, True)] * 5


def test_new_backups_never_delete_those_of_the_former_book(client, shared):
    former = names(shared)
    back_up(client, shared, KEEP + 2)
    assert former < names(shared)
    own = [b for b in listed(client, shared) if not b["other_book"]]
    assert sorted(b["reason"] for b in own) == ["auto"] * KEEP + ["manual"] * KEEP
    # The newest ones stay
    back_up(client, shared, 1)
    assert [b for b in own if b["name"] in names(shared)] == own[:2]


def test_restoring_another_book_needs_a_confirmation(client, shared):
    write_book(shared, ["Neues Buch."])
    back_up(client, shared, 1)
    before = names(shared)
    old = next(b for b in listed(client, shared) if b["other_book"])

    refused = restore(client, shared, old["name"])
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == {
        "code": "backup.other_book",
        "params": {"title": NEW, "other": OLD},
    }
    assert names(shared) == before
    assert projects.get_project(shared).title == NEW

    replaced = restore(client, shared, old["name"], other_book=True)
    assert replaced.status_code == 200, replaced.text
    assert projects.get_project(shared).title == OLD
    assert chapters.current_content(shared, 2) == "Eigene Wendung."

    # Now the new book is the other one, and the way back asks as well
    safety = replaced.json()["safety_backup"]
    assert {b["name"]: b["other_book"] for b in listed(client, shared)}[safety] is True
    assert restore(client, shared, safety).status_code == 409
    assert restore(client, shared, safety, other_book=True).status_code == 200
    assert chapters.current_content(shared, 1) == "Neues Buch."
    assert before < names(shared)


def test_a_copy_of_another_book_needs_no_confirmation(client, shared):
    old = next(b for b in listed(client, shared) if b["other_book"])
    copy = restore(client, shared, old["name"], mode="copy")
    assert copy.status_code == 200, copy.text
    assert copy.json()["project"]["title"] == OLD
    assert projects.get_project(shared).title == NEW


def test_a_book_replaced_by_an_import_keeps_its_backups(client, project):
    slug = project["slug"]
    back_up(client, slug, KEEP)
    former = names(slug)
    archive = _export(client, create(client, title=NEW))
    response = _upload(
        client, "/api/backup/import", archive, slug=slug, replace=True, other_book=True
    )
    assert response.status_code == 201, response.text
    back_up(client, slug, KEEP + 1)
    assert former < names(slug)
    others = {b["name"] for b in listed(client, slug) if b["other_book"]}
    assert others == former | {response.json()["safety_backup"]}


def test_an_import_over_another_book_needs_a_confirmation(client, project, variant):
    archive = discard(client, variant).read_bytes()
    take_over(client, variant, NEW)
    info = _upload(client, "/api/backup/inspect", archive).json()
    assert info["exists"] is True
    assert (info["existing"]["title"], info["existing"]["other_book"]) == (NEW, True)

    form = {"slug": variant, "replace": True}
    refused = _upload(client, "/api/backup/import", archive, **form)
    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"] == {
        "code": "backup.other_book",
        "params": {"title": NEW, "other": OLD},
    }
    assert projects.get_project(variant).title == NEW
    replaced = _upload(client, "/api/backup/import", archive, **form, other_book=True)
    assert replaced.status_code == 201, replaced.text
    assert projects.get_project(variant).title == OLD

    # The same book: the question names it by the title it has here
    client.patch(f"/api/projects/{variant}", json={"title": "Neuer Titel"})
    info = _upload(client, "/api/backup/inspect", archive).json()
    assert (info["existing"]["title"], info["existing"]["other_book"]) == ("Neuer Titel", False)
    assert _upload(client, "/api/backup/import", archive, **form).status_code == 201


def test_a_project_folder_copied_by_hand_has_its_own_backups(client, project):
    slug = project["slug"]
    back_up(client, slug, KEEP)
    before = names(slug)
    # Its project.yaml still has the slug and the creation time of the original
    shutil.copytree(projects.project_dir(slug), projects.projects_root() / "kopie")
    back_up(client, "kopie", KEEP + 1)
    assert names(slug) == before
    assert len(names("kopie")) == 2 * KEEP


# --- What makes it the same book ----------------------------------------------------------


def test_a_new_title_makes_no_other_book(client, project):
    slug = project["slug"]
    back_up(client, slug, 1)
    client.patch(f"/api/projects/{slug}", json={"title": "Neuer Titel"})
    back_up(client, slug, 1)
    assert [(b["title"], b["other_book"]) for b in listed(client, slug)] == [
        ("Neuer Titel", False),
        ("Neuer Titel", False),
        (project["title"], False),
        (project["title"], False),
    ]
    assert restore(client, slug, listed(client, slug)[-1]["name"]).status_code == 200
    back_up(client, slug, KEEP)
    assert len(listed(client, slug)) == 2 * KEEP + 1  # and the one before the restore


def test_the_same_title_makes_no_same_book(client, variant):
    discard(client, variant)
    take_over(client, variant, OLD)
    assert {(b["title"], b["other_book"]) for b in listed(client, variant)} == {(OLD, True)}


def test_a_backup_of_an_unknown_book_is_neither_counted_nor_deleted(client, project):
    slug = project["slug"]
    back_up(client, slug, 1)
    source = next((auto.backup_root() / slug).glob("*_manual*")).read_bytes()

    def without_date(text: bytes) -> bytes:
        return b"\n".join(x for x in text.split(b"\n") if not x.startswith(b"created_at"))

    unknown = {
        "20990101": b"no archive",
        "20990102": _replace_file(source, PREFIX + "project.yaml", without_date),
        "20990103": _rewrite(source, lambda n, c: None if n.endswith("project.yaml") else (n, c)),
        "20990104": _replace_file(source, PREFIX + "project.yaml", lambda _: b"title: [\n"),
    }
    paths = [
        auto.backup_root() / slug / f"{slug}_{d}-120000-000000_manual{auto.SUFFIX}" for d in unknown
    ]
    for path, content in zip(paths, unknown.values(), strict=True):
        path.write_bytes(content)

    back_up(client, slug, KEEP + 1)
    assert all(path.is_file() for path in paths)
    found = listed(client, slug)
    assert sum(b["reason"] == "manual" and not b["other_book"] for b in found) == KEEP
    # Only the file that is no archive is missing in the list
    assert [b["name"] for b in found if b["other_book"]] == [p.name for p in paths[:0:-1]]
