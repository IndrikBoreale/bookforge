"""Adopting a plot variant (M31): one test per kind of data in the table of the spec."""

import json

import pytest

from app.backup import archive, auto
from app.backup.models import BackupSettings
from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.learning import exemplars
from app.outline import store as outline
from app.outline.models import (
    OutlineEntryInput,
)
from app.projects import store as projects
from app.projects.db import connect
from app.relations import store as relations
from app.relations.models import RelationInput
from app.timeline import store as timeline
from app.timeline.models import StateCreate, TimelineUpdate
from tests.helpers import series as series_helpers
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, adopt, branch, dump, files, preview, rows

series = series_helpers.series
ISSUE = {"category": "logic", "severity": "high"}


def entry(slug: str, name: str, type: str = "character", **values) -> int:
    return bible.create_entity(slug, EntityCreate(type=type, name=name, **values)).id


def names(slug: str) -> set[str]:
    return {e.name for e in bible.list_entities(slug)}


@pytest.fixture
def book(client, project):
    """Four approved chapters with an outline."""
    slug = project["slug"]
    outline.save_outline(slug, [OutlineEntryInput(title=f"Plan {n}") for n in range(1, 5)])
    write_book(slug, [f"Text {n}." for n in range(1, 5)])
    return slug


@pytest.fixture
def variant(client, book):
    """From chapter 3 on: chapter 3 approved, chapter 4 planned."""
    slug = branch(client, book)
    chapters.add_version(slug, 3, "Eigene Wendung hier.", "generated")
    chapters.mark_approved(slug, 3, "Neu 3")
    return slug


def test_replaces_the_chapters_from_the_branch_on(client, book, variant):
    mara, jon = entry(variant, "Mara"), entry(variant, "Jon")
    timeline.set_entry(variant, 3, TimelineUpdate(time_anchor="Winter"))
    timeline.create_state(variant, 3, StateCreate(entity_id=mara, location="Turm"))
    relations.create(variant, RelationInput(a_id=mara, b_id=jon, kind="love", chapter=3))
    add_rows(variant, "chapter_questions", {"chapter": 3, "question": "?", "entity_id": jon})
    add_rows(variant, "story_recaps", {"through": 3, "fingerprint": "v", "text": "t"})
    add_rows(variant, "beta_recaps", {"chapter": 3, "text_hash": "v", "recap": "r"})
    reaction = {"chapter": 3, "persona_id": 1, "input_hash": "h", "text_hash": "h"}
    add_rows(variant, "beta_reactions", reaction)
    # The original's own data, before and after the branch
    ours = entry(book, "Alt")
    for number in (2, 4):
        timeline.create_state(book, number, StateCreate(entity_id=ours, location="Hafen"))
    timeline.set_entry(book, 4, TimelineUpdate(time_anchor="Sommer"))
    # A relationship may name a chapter that does not exist
    relations.create(book, RelationInput(a_id=ours, b_id=entry(book, "B"), kind="love", chapter=9))
    with connect(variant) as conn:
        conn.execute("UPDATE outline_entries SET title = 'Neuer Plan' WHERE number = 4")
    wanted = {
        sql: rows(variant, sql)
        for sql in (
            "SELECT * FROM chapters WHERE number > 2",
            "SELECT * FROM chapter_versions WHERE chapter > 2 ORDER BY id",
            "SELECT * FROM outline_entries",
            "SELECT * FROM chapter_timeline",
            "SELECT * FROM entity_states WHERE chapter > 2",
            "SELECT * FROM relations",
            "SELECT * FROM chapter_questions",
            "SELECT * FROM story_recaps",
            "SELECT * FROM beta_recaps",
            "SELECT * FROM beta_reactions",
        )
    }
    before = rows(book, "SELECT * FROM chapters WHERE number < 3")

    answer = adopt(client, variant)
    for sql, found in wanted.items():
        assert rows(book, sql) == found != [], sql
    assert rows(book, "SELECT * FROM chapters WHERE number < 3") == before
    assert rows(book, "SELECT entity_id FROM entity_states WHERE chapter = 2") == [(ours,)]
    assert (answer["original"], answer["variant_kept"]) == (book, False)
    assert projects.stored(variant) is None
    assert client.get(f"/api/projects/{book}/variants").json()["variants"] == []


def test_a_shorter_variant_leaves_nothing_of_the_longer_original(client, book, variant):
    outline.save_outline(
        variant, [OutlineEntryInput(title=f"Plan {n}") for n in (1, 2, 3)], target_chapters=3
    )
    chapters.delete_chapter(variant, 4)
    adopt(client, variant)
    assert [c.number for c in chapters.list_chapters(book)] == [1, 2, 3]
    plan = outline.get_outline(book)
    assert [e.number for e in plan.entries] == [1, 2, 3] and plan.target_chapters == 3


def test_the_originals_shared_chapters_and_settings_stay(client, book, variant):
    chapters.unlock_for_fix(book, 2)
    chapters.add_version(book, 2, "Verbessert.", "manual")
    chapters.mark_approved(book, 2, "S")
    client.patch(f"/api/projects/{book}", json={"dictionary": ["Skarvik"]})
    client.patch(f"/api/projects/{variant}", json={"dictionary": ["Turm"], "description": "V"})
    projects.save_script_file(variant, "neu.md", b"Neu")
    with connect(variant) as conn:
        conn.execute("INSERT INTO marketing VALUES (1, '{}', '2026-01-01')")
    project = projects.get_project(book)
    assert preview(client, variant)["shared_changed"] == [2]
    adopt(client, variant)
    assert chapters.current_content(book, 2) == "Verbessert."
    kept = projects.get_project(book).model_dump(exclude={"updated_at"})
    assert kept == project.model_dump(exclude={"updated_at"})
    assert "neu.md" not in [f.name for f in projects.list_script_files(book)]
    assert rows(book, "SELECT 1 FROM marketing") == []


def test_outline_entries_only_the_variant_has_fill_the_gap(client, project):
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    made = branch(client, slug, 3)
    outline.save_outline(made, [OutlineEntryInput(title=t) for t in ("A", "B", "C")])
    # Meanwhile the original got an entry of its own for chapter 1
    outline.save_outline(slug, [OutlineEntryInput(title="Eigen")])
    adopt(client, made)
    assert [e.title for e in outline.get_outline(slug).entries] == ["Eigen", "B", "C"]


def test_findings_that_involve_replaced_chapters_are_the_variants(client, book, variant):
    kept, gone = add_rows(
        book, "chapter_issues", {"chapters": "[1, 2]", **ISSUE}, {"chapters": "[2, 4]", **ISSUE}
    )
    new, shared = add_rows(
        variant, "chapter_issues", {"chapters": "[2, 3]", **ISSUE}, {"chapters": "[1]", **ISSUE}
    )
    for slug, ids in ((book, (kept, gone)), (variant, (new, shared))):
        add_rows(slug, "issue_fixes", *({"issue_id": i, "status": "ready"} for i in ids))
    adopt(client, variant)
    assert rows(book, "SELECT id FROM chapter_issues ORDER BY id") == [(kept,), (new,)]
    assert rows(book, "SELECT issue_id FROM issue_fixes ORDER BY issue_id") == [(kept,), (new,)]


# --- Reports and files ----------------------------------------------------------------


@pytest.mark.parametrize("own", [True, False])
def test_reports_are_the_variants_or_none(client, book, variant, own):
    for slug in (book, variant) if own else (book,):
        add_rows(slug, "book_reports", {"data": json.dumps(slug)})
        report = projects.project_dir(slug) / "beta_readers" / "report.json"
        report.parent.mkdir()
        report.write_text(slug, "utf-8")
    adopt(client, variant)
    wanted = [(json.dumps(variant),)] if own else []
    assert rows(book, "SELECT data FROM book_reports") == wanted
    assert files(book).get("beta_readers/report.json") == (variant.encode() if own else None)


def test_files_of_the_chapters_are_the_variants(client, book, variant):
    rating = {"content_hash": "h", "rated_at": "2026-01-01T00:00:00Z"}
    for slug in (book, variant):
        root = projects.project_dir(slug)
        for folder in ("craft", "autopilot", "export"):
            (root / folder).mkdir(exist_ok=True)
        for number in (2, 3, 4) if slug == book else (3,):
            (root / "craft" / f"chapter-{number}.json").write_text(slug, "utf-8")
            (root / "autopilot" / f"chapter-{number}.json").write_text(slug, "utf-8")
        ratings = {n: {"chapter": n, **rating} for n in ((2, 4) if slug == book else (3,))}
        (root / "content_notes.json").write_text(json.dumps({"ratings": ratings, "text": slug}))
        (root / "export" / "buch.docx").write_text(slug, "utf-8")
    adopt(client, variant)
    found = files(book)
    assert found["chapters/02-t2.md"] == b"# T2\n\nText 2.\n".replace(b"\n", _newline(found))
    assert b"Eigene Wendung hier." in found["chapters/03-t3.md"]
    assert not [name for name in found if name.startswith("chapters/04")]
    assert found["craft/chapter-2.json"] == book.encode()
    assert found["craft/chapter-3.json"] == variant.encode()
    assert "craft/chapter-4.json" not in found
    assert [n for n in found if n.startswith("autopilot/")] == ["autopilot/chapter-2.json"]
    notes = json.loads(found["content_notes.json"])
    assert set(notes["ratings"]) == {"2", "3"} and notes["text"] == book
    assert found["export/buch.docx"] == book.encode()
    assert "variant.json" not in found


def _newline(found: dict[str, bytes]) -> bytes:
    return b"\r\n" if b"\r\n" in found["chapters/03-t3.md"] else b"\n"


# --- Style examples, translation ------------------------------------------------------


def test_style_examples_follow_the_adopted_chapters(client, book, variant, monkeypatch):
    done = []
    monkeypatch.setattr(exemplars, "refresh", done.append)
    adopt(client, variant)
    assert done == [book]


def test_names_the_translation(client, book, variant):
    client.post("/api/projects", json={"title": "The Light", "language": "en", "genre": "fantasy"})
    other = client.get("/api/projects").json()
    target = next(p["slug"] for p in other if p["title"] == "The Light")
    projects.set_translation_of(target, book)
    before = dump(target)
    assert adopt(client, variant)["translation"] == "The Light"
    assert dump(target) == before


# --- Preview, backups, other variants ---------------------------------------------------


def test_the_preview_changes_nothing(client, book, variant):
    chapters.reopen(book, 4)
    state = [(dump(s), files(s)) for s in (book, variant)]
    found = preview(client, variant)
    assert [(dump(s), files(s)) for s in (book, variant)] == state
    assert found["replaced"] == [
        {"number": 3, "title": "T3", "words": 1, "changed": False},
        {"number": 4, "title": "T4", "words": 1, "changed": True},
    ]
    assert (found["chapters"], found["approved"], found["words"]) == (2, 1, 3)
    assert found["shared_changed"] == [] and found["translation"] is None


def test_both_backups_bring_the_old_state_back(client, book, variant):
    auto.save_settings(BackupSettings(keep=1))
    for slug in (book, variant):
        auto.create_backup(slug)
    paths = adopt(client, variant)["backups"]
    assert [archive.read_manifest(p).project.slug for p in paths] == [book, variant]
    assert {archive.read_manifest(p).reason for p in paths} == {"pre-adopt"}
    assert [len(list((auto.backup_root() / s).iterdir())) for s in (book, variant)] == [2, 2]
    for path in paths:
        with open(path, "rb") as file:
            done = client.post("/api/backup/import", files={"file": file}, data={"replace": "true"})
        assert done.status_code == 201, done.text
    assert chapters.current_content(book, 3) == "Text 3."
    assert chapters.current_content(variant, 3) == "Eigene Wendung hier."
    assert projects.stored(variant).variant_of == book


def test_other_variants_see_the_adopted_chapters_as_a_change(client, book, variant):
    early, late = branch(client, book, 2, "Früh"), branch(client, book, 5, "Spät")
    before = [(dump(s), files(s)) for s in (early, late)]
    adopt(client, variant)
    assert [(dump(s), files(s)) for s in (early, late)] == before
    infos = client.get(f"/api/projects/{book}/variants").json()["variants"]
    changed = {v["slug"]: [(c["number"], c["state"]) for c in v["changed"]] for v in infos}
    assert changed == {early: [], late: [(3, "ready"), (4, "open")]}
    # The next one can be adopted too
    adopt(client, early)
    assert [c.status for c in chapters.list_chapters(book)] == ["approved", *["planned"] * 3]
