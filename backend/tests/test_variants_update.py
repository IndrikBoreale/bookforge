"""Taking the shared chapters of a plot variant over again (M31): what is copied, when it is
refused, and that a failure leaves the variant as it was."""

import json
import shutil

import pytest

from app.bible import store as bible
from app.bible.models import EntityCreate
from app.chapters import store as chapters
from app.generation import pipeline
from app.jobs import runner
from app.migrations import ID_RANGE, last_id
from app.outline import store as outline
from app.outline.models import OutlineEntryInput
from app.projects import store as projects
from app.projects.db import connect
from app.relations import store as relations
from app.relations.models import RelationInput
from app.series import bible as series_bible
from app.timeline import store as timeline
from app.timeline.models import StateCreate, TimelineUpdate
from app.variants import ranges, shared, transfer
from tests.helpers import series as series_helpers
from tests.helpers import threads
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, branch, dump, files, rows, series_dump

series = series_helpers.series


def changed(client, slug: str) -> list[tuple[int, str]]:
    [info] = client.get(f"/api/projects/{slug}/variants").json()["variants"]
    return [(c["number"], c["state"]) for c in info["changed"]]


def update(client, slug: str, code: str | None = None) -> dict:
    response = client.post(f"/api/projects/{slug}/variants/update")
    if code is None:
        assert response.status_code == 200, response.text
        return response.json()
    detail = response.json()["detail"]
    assert detail["code"] == code
    return detail["params"]


def rewrite(slug: str, number: int, text: str, approve: bool = True) -> None:
    """The author opens an approved chapter again, although later ones exist."""
    chapters.unlock_for_fix(slug, number)
    chapters.add_version(slug, number, text, "manual")
    if approve:
        chapters.mark_approved(slug, number, f"Neue Zusammenfassung {number}")


def character(slug: str, name: str) -> int:
    return bible.create_entity(slug, EntityCreate(type="character", name=name)).id


@pytest.fixture
def book(client, project):
    """Four approved chapters with an outline."""
    slug = project["slug"]
    entries = [OutlineEntryInput(title=f"Plan {n}", goal=f"Ziel {n}") for n in range(1, 5)]
    outline.save_outline(slug, entries)
    write_book(slug, [f"Text {n}." for n in range(1, 5)])
    return slug


@pytest.fixture
def variant(client, book):
    """From chapter 3 on, with a chapter of its own."""
    slug = branch(client, book)
    chapters.add_version(slug, 3, "Eigene Wendung.", "generated")
    return slug


def test_a_new_variant_has_nothing_to_take_over(client, book, variant):
    assert changed(client, book) == changed(client, variant) == []
    before = dump(variant)
    update(client, variant)
    assert dump(variant) == before


def test_nothing_happens_by_itself_and_later_chapters_do_not_count(client, book, variant):
    rewrite(book, 4, "Anders.")
    assert changed(client, variant) == []
    rewrite(book, 2, "Neuer Text 2.")
    assert changed(client, book) == changed(client, variant) == [(2, "ready")]
    assert chapters.current_content(variant, 2) == "Text 2."


def test_takes_a_changed_chapter_over_with_everything(client, book, variant):
    mara, jon = character(book, "Mara"), character(book, "Jon")
    rewrite(book, 2, "Neuer Text 2.")
    timeline.set_entry(book, 2, TimelineUpdate(time_anchor="Winter"))
    timeline.create_state(book, 2, StateCreate(entity_id=mara, location="Turm"))
    relations.create(book, RelationInput(a_id=mara, b_id=jon, kind="love", chapter=2))
    with connect(book) as conn:
        conn.execute("UPDATE outline_entries SET goal = 'Neues Ziel' WHERE number = 2")
    issue = {"category": "logic", "severity": "high"}
    ids = add_rows(
        book, "chapter_issues", {"chapters": "[1, 2]", **issue}, {"chapters": "[2, 4]", **issue}
    )
    add_rows(book, "issue_fixes", *({"issue_id": i, "status": "ready"} for i in ids))
    stale = add_rows(
        variant, "chapter_issues", {"chapters": "[2]", **issue}, {"chapters": "[2, 3]", **issue}
    )
    recap = {"fingerprint": "f", "text": "t"}
    add_rows(book, "story_recaps", {"through": 2, **recap}, {"through": 4, **recap})
    root, copy = projects.project_dir(book), projects.project_dir(variant)
    (root / "craft").mkdir()
    (root / "craft" / "chapter-2.json").write_text("{}", "utf-8")
    rating = {"chapter": 2, "content_hash": "h", "rated_at": "2026-01-01T00:00:00Z"}
    (root / "content_notes.json").write_text(json.dumps({"ratings": {2: rating}, "text": "O"}))
    original, own = (
        (dump(book), files(book)),
        rows(variant, "SELECT * FROM chapters WHERE number>2"),
    )

    answer = update(client, variant)
    assert answer["variants"][0]["changed"] == []
    assert (dump(book), files(book)) == original
    assert rows(variant, "SELECT * FROM chapters WHERE number > 2") == own
    assert chapters.current_content(variant, 3) == "Eigene Wendung."
    for sql in (
        "SELECT * FROM chapters WHERE number < 3",
        "SELECT * FROM chapter_versions WHERE chapter < 3 ORDER BY id",
        "SELECT * FROM outline_entries ORDER BY number",
        "SELECT * FROM chapter_timeline",
        "SELECT * FROM entity_states",
        "SELECT * FROM relations",
        "SELECT * FROM story_recaps WHERE through < 3",
    ):
        assert rows(variant, sql) == rows(book, sql) != [], sql
    assert chapters.get_chapter(variant, 2).version_count == 2
    # Entries the original added since come along under their own IDs
    assert {(e.id, e.name) for e in bible.list_entities(variant)} == {(mara, "Mara"), (jon, "Jon")}
    # Findings about shared chapters only are the original's now, the variant's own one stays
    assert rows(variant, "SELECT id FROM chapter_issues ORDER BY id") == [(ids[0],), (stale[1],)]
    assert rows(variant, "SELECT issue_id FROM issue_fixes") == [(ids[0],)]
    assert rows(variant, "SELECT through FROM story_recaps") == [(2,)]
    assert (copy / "chapters" / "02-t2.md").read_text("utf-8") == "# T2\n\nNeuer Text 2.\n"
    assert (copy / "craft" / "chapter-2.json").is_file()
    notes = json.loads((copy / "content_notes.json").read_text("utf-8"))
    assert set(notes["ratings"]) == {"2"} and notes["text"] == ""


def test_only_the_changed_chapters_are_replaced(client, book, variant):
    with connect(book) as conn:
        conn.execute("UPDATE chapters SET summary = 'Neu' WHERE number = 1")
    rewrite(book, 2, "Neu.")
    update(client, variant)
    assert chapters.get_chapter(variant, 1).summary != "Neu"
    assert chapters.get_chapter(variant, 2).summary == "Neue Zusammenfassung 2"


def test_a_removed_entry_stays_removed(client, book):
    mara, jon = character(book, "Mara"), character(book, "Jon")
    slug = branch(client, book)
    bible.delete_entity(slug, jon)
    rewrite(book, 2, "Neu.")
    timeline.create_state(book, 2, StateCreate(entity_id=mara, location="Turm"))
    timeline.create_state(book, 2, StateCreate(entity_id=jon, location="Hafen"))
    relations.create(book, RelationInput(a_id=mara, b_id=jon, kind="love", chapter=2))
    question = {"chapter": 2, "question": "?", "entity_id": jon}
    add_rows(book, "chapter_questions", question)
    update(client, slug)
    assert [e.name for e in bible.list_entities(slug)] == ["Mara"]
    assert rows(slug, "SELECT entity_id FROM entity_states") == [(mara,)]
    assert rows(slug, "SELECT 1 FROM relations") == []
    assert rows(slug, "SELECT entity_id FROM chapter_questions") == [(None,)]


def test_an_entry_of_the_same_name_is_used(client, book, variant):
    own, theirs = character(variant, "Mara"), character(book, "mara")
    clash = bible.create_entity(book, EntityCreate(type="place", name="Turm")).id
    character(variant, "Turm")
    rewrite(book, 2, "Neu.")
    timeline.create_state(book, 2, StateCreate(entity_id=theirs, location="Turm"))
    timeline.create_state(book, 2, StateCreate(entity_id=clash, condition="brennt"))
    update(client, variant)
    used = rows(variant, "SELECT entity_id FROM entity_states ORDER BY entity_id")
    assert used == sorted([(own,), (clash,)])
    assert bible.get_entity(variant, clash).name == "Turm (2)"


def test_an_entry_promoted_since_is_the_variants_own(client, series, project):
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    jon = character(slug, "Jon")
    series_bible.promote(series["slug"], slug, bible.list_entities(slug)[-1].id)
    made = branch(client, slug)
    late = character(slug, "Spät")
    for entity_id in (jon, late):
        series_bible.promote(series["slug"], slug, entity_id)
    entries = {e.name: -e.id for e in series_bible.list_entities(series["slug"])}
    rewrite(slug, 1, "Neu.")
    for entity_id in entries.values():
        timeline.create_state(slug, 1, StateCreate(entity_id=entity_id, location="Hafen"))
    before = series_dump(series["slug"])
    update(client, made)
    assert series_dump(series["slug"]) == before
    names = {e.name: e.id for e in bible.list_entities(made)}
    assert names["Jon"] == jon and set(names) == {"Jon", "Spät"}
    assert {s.entity_id for s in timeline.list_states(made)} == {
        jon,
        names["Spät"],
        entries["Mara Lindqvist"],
    }


def test_waits_for_a_chapter_the_original_reopened(client, book, variant):
    rewrite(book, 1, "Neu 1.")
    # Only opened again: the text is still the one the variant has
    chapters.unlock_for_fix(book, 2)
    assert changed(client, variant) == [(1, "ready")]
    chapters.add_version(book, 2, "Halb fertig.", "manual")
    assert changed(client, variant) == [(1, "ready"), (2, "open")]
    before = dump(variant)
    assert update(client, variant, "variants.shared_open") == {"numbers": "2"}
    assert dump(variant) == before
    chapters.mark_approved(book, 2, "S")
    update(client, variant)
    assert chapters.current_content(variant, 2) == "Halb fertig."


def test_keeps_a_chapter_the_original_deleted(client, project):
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    made = branch(client, slug)
    chapters.reopen(slug, 2)
    chapters.delete_chapter(slug, 2)
    assert changed(client, made) == [(2, "deleted")]
    assert update(client, made, "variants.shared_open") == {"numbers": "2"}
    assert chapters.current_content(made, 2) == "Zwei."


def test_keeps_an_outline_entry_the_original_does_not_have(client, project):
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    made = branch(client, slug)
    outline.save_outline(made, [OutlineEntryInput(title=t) for t in ("A", "B", "C")])
    rewrite(slug, 1, "Neu.")
    update(client, made)
    assert [e.title for e in outline.get_outline(made).entries] == ["A", "B", "C"]
    assert changed(client, made) == []


@pytest.mark.parametrize("where", ["book", "variant"])
def test_waits_for_running_work(client, book, variant, where, monkeypatch):
    rewrite(book, 2, "Neu.")
    slug = {"book": book, "variant": variant}[where]
    pending = threads.hold(monkeypatch)
    runner.start("scene_plans", slug, 1, "beats", lambda job: None)
    title = projects.get_project(slug).title
    assert update(client, variant, "variants.job_running") == {"title": title}
    pending[0]()
    with pipeline.BUSY.guard((slug, 3), "chapter.busy"):
        update(client, variant, "variants.job_running")
    update(client, variant)


def test_needs_a_variant_and_its_original(client, book, variant):
    update(client, book, "variants.no_variant")
    shutil.rmtree(projects.project_dir(book))
    assert changed(client, variant) == []
    assert update(client, variant, "variants.original_missing") == {"slug": book}


@pytest.mark.parametrize("step", ["copy_findings", "copy_files", "store_at"])
def test_an_error_leaves_the_variant_as_it_was(client, book, variant, step, monkeypatch):
    rewrite(book, 1, "Neu 1.")
    rewrite(book, 2, "Neu 2.")
    with connect(book) as conn:
        conn.execute("UPDATE chapters SET title = 'Anders' WHERE number = 2")
    chapters.mark_approved(book, 2, "S")
    module = shared if step == "store_at" else transfer
    real = getattr(module, step)

    def fail(*args):
        real(*args)
        raise OSError("disk full")

    before = (dump(variant), files(variant))
    monkeypatch.setattr(module, step, fail)
    with pytest.raises(OSError, match="disk full"):
        client.post(f"/api/projects/{variant}/variants/update")
    assert (dump(variant), files(variant)) == before
    monkeypatch.setattr(module, step, real)
    assert changed(client, variant) == [(1, "ready"), (2, "ready")]
    update(client, variant)
    assert "chapters/02-anders.md" in files(variant) and "chapters/02-t2.md" not in files(variant)


def test_keeps_ids_apart_after_the_original_was_restored(client, book, variant):
    """The original then counts in a later range than the variant."""
    with connect(book) as conn, connect(variant) as own:
        ranges.assign(conn, last_id(own) // ID_RANGE + 5)
    rewrite(book, 2, "Neu.")
    update(client, variant)
    new = [
        add_rows(
            s, "chapter_versions", {"chapter": 3, "version": 9, "kind": "manual", "content": "x"}
        )[0]
        for s in (book, variant)
    ]
    assert new[0] // ID_RANGE != new[1] // ID_RANGE


def test_replaces_a_relationship_moved_to_another_chapter(client, book):
    mara, jon = character(book, "Mara"), character(book, "Jon")
    made = relations.create(book, RelationInput(a_id=mara, b_id=jon, kind="love", chapter=1))
    slug = branch(client, book)
    with connect(book) as conn:
        conn.execute("UPDATE relations SET chapter = 2 WHERE id = ?", (made.id,))
    rewrite(book, 2, "Neu.")
    update(client, slug)
    assert rows(slug, "SELECT id, chapter FROM relations") == [(made.id, 2)]
