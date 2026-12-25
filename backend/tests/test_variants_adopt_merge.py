"""Adopting a plot variant (M31): what both versions may have changed: threads, setups,
Story Bible, series and lists."""

import pytest

from app.appendix import service as appendix
from app.appendix.models import StoredAppendix
from app.audiobook import service as audiobook
from app.audiobook.models import Pronunciation, StoredAudiobook
from app.beta_readers import store as personas
from app.beta_readers.models import PersonaCreate, PersonaUpdate
from app.bible import store as bible
from app.bible.models import EntityCreate, EntityUpdate, Voice
from app.chapters import store as chapters
from app.outline import store as outline
from app.outline.models import (
    OutlineEntryInput,
    SetupInput,
    SetupUpdate,
    ThreadEvent,
    ThreadInput,
    ThreadUpdate,
)
from app.projects import store as projects
from app.series import bible as series_bible
from app.timeline import store as timeline
from app.timeline.models import StateCreate
from tests.helpers import series as series_helpers
from tests.helpers.series import write_book
from tests.helpers.variants import add_rows, adopt, branch, preview, rows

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


# --- Threads and setups ---------------------------------------------------------------


def event(chapter: int, kind: str = "developed", note: str = "") -> ThreadEvent:
    return ThreadEvent(chapter=chapter, kind=kind, note=note)


def test_threads_are_the_variants_with_the_originals_events_before_the_branch(client, book):
    def thread(slug, title, *events, **values):
        return outline.create_thread(slug, ThreadInput(title=title, events=events, **values)).id

    changed, same, deleted = (thread(book, t, event(1, "opened")) for t in ("A", "B", "C"))
    closed = thread(book, "D")
    made = branch(client, book)
    outline.update_thread(made, changed, ThreadUpdate(title="A neu", events=[event(3)]))
    outline.update_thread(made, same, ThreadUpdate(events=[event(1, "opened", "mein"), event(3)]))
    outline.delete_thread(made, deleted)
    own = thread(made, "Eigen", event(3, "opened"))
    # In the original: an event before the branch, one after it, and new threads
    events = [event(1, "opened"), event(2, "resolved", "neu"), event(4)]
    outline.update_thread(book, changed, ThreadUpdate(events=events))
    # Resolved by hand, without saying where: that may belong to the replaced turn
    outline.update_thread(book, closed, ThreadUpdate(status="resolved"))
    early = thread(book, "Früh", event(2, "opened"), event(4, "resolved"), status="resolved")
    planned = thread(book, "Geplant", planned_open_chapter=2)
    thread(book, "Spät", event(4, "opened"))

    adopt(client, made)
    found = {t.id: t for t in outline.list_threads(book)}
    assert set(found) == {changed, same, closed, own, early, planned}
    assert found[closed].status == "opened"
    assert found[changed].title == "A neu" and found[changed].status == "resolved"
    assert [(e.chapter, e.note) for e in found[changed].events] == [(1, ""), (2, "neu"), (3, "")]
    assert [e.note for e in found[same].events] == ["mein", ""]
    assert [e.chapter for e in found[early].events] == [2] and found[early].status == "opened"


def test_a_thread_status_set_by_hand_survives_adopting(client, book):
    """The same rules as for a deleted chapter: the events decide, except where the author did."""

    def thread(slug, title, *events, **values):
        return outline.create_thread(slug, ThreadInput(title=title, events=events, **values)).id

    closed = event(1, "resolved")
    reopened = thread(book, "Wieder offen", closed, status="opened")
    reopened_there = thread(book, "In der Variante", closed, status="resolved")
    goes_on = thread(book, "Geht weiter", closed, status="opened")
    undone = thread(book, "Zurückgenommen", closed, status="resolved")
    made = branch(client, book)
    outline.update_thread(made, reopened_there, ThreadUpdate(status="opened"))
    for thread_id in (reopened, reopened_there):
        outline.update_thread(book, thread_id, ThreadUpdate(description="geändert"))
    # The original's chapters before the branch say something new
    later = [closed, event(2, "developed")]
    outline.update_thread(book, goes_on, ThreadUpdate(events=later))
    outline.update_thread(book, undone, ThreadUpdate(events=[event(1, "opened")], status="opened"))
    # Added in the original, closed by hand, then its chapter 4 goes
    events = [event(2, "opened"), event(4)]
    by_hand = thread(book, "Von Hand beendet", *events, status="resolved")

    adopt(client, made)
    assert {t.id: t.status for t in outline.list_threads(book)} == {
        reopened: "opened",
        reopened_there: "opened",
        goes_on: "developed",
        undone: "opened",
        by_hand: "resolved",
    }


def test_setups_are_the_variants_and_those_added_before_the_branch(client, book):
    def setup(slug, text, chapter, **values):
        data = SetupInput(description=text, planted_chapter=chapter, **values)
        return outline.create_setup(slug, data).id

    paid, both, deleted = (setup(book, t, 1) for t in ("A", "B", "C"))
    made = branch(client, book)
    done = SetupUpdate(status="paid_off", resolved_chapter=2)
    outline.update_setup(book, paid, done)
    outline.update_setup(book, both, done)
    outline.update_setup(made, both, SetupUpdate(status="paid_off", resolved_chapter=3))
    outline.delete_setup(made, deleted)
    own = setup(made, "Eigen", 3)
    late = outline.create_thread(book, ThreadInput(title="Spät", events=[event(4)])).id
    early = setup(book, "Früh", 2, status="paid_off", resolved_chapter=4, thread_id=late)
    setup(book, "Spät", 4)

    adopt(client, made)
    found = {s.id: s for s in outline.list_setups(book)}
    assert set(found) == {paid, both, own, early}
    assert (found[paid].resolved_chapter, found[both].resolved_chapter) == (2, 3)
    # Paid off in a replaced chapter, by a thread that is gone
    assert (found[early].status, found[early].thread_id) == ("planted", None)


# --- Story Bible ----------------------------------------------------------------------


def test_the_side_that_changed_an_entry_wins(client, book):
    ids = {n: entry(book, n, description="alt") for n in ("Orig", "Var", "Beide", "Keiner")}
    made = branch(client, book)
    for slug, name in ((book, "Orig"), (book, "Beide"), (made, "Var"), (made, "Beide")):
        text, voice = f"von {slug}", Voice(style=slug)
        bible.update_entity(slug, ids[name], EntityUpdate(description=text, voice=voice))
    adopt(client, made)
    found = {n: bible.get_entity(book, i) for n, i in ids.items()}
    assert {n: e.description for n, e in found.items()} == {
        "Orig": f"von {book}",
        "Var": f"von {made}",
        "Beide": f"von {made}",
        "Keiner": "alt",
    }
    assert (found["Orig"].voice.style, found["Var"].voice.style) == (book, made)


def test_entries_added_and_deleted_since_the_branch(client, book):
    gone, unused, needed = (entry(book, n) for n in ("Gestrichen", "Ungenutzt", "Gebraucht"))
    made = branch(client, book)
    bible.delete_entity(made, gone)
    for entity_id in (unused, needed):
        bible.delete_entity(book, entity_id)
    timeline.create_state(made, 3, StateCreate(entity_id=needed, location="Turm"))
    entry(made, "Neu")
    entry(book, "Früh", first_chapter=2)
    entry(book, "Allgemein")
    entry(book, "Spät", first_chapter=4)
    entry(book, "Vorschlag", first_chapter=4, status="proposed")
    expected = ["Gestrichen", "Spät"]
    assert preview(client, made)["dropped"] == expected
    assert adopt(client, made)["dropped"] == expected
    assert names(book) == {"Gebraucht", "Neu", "Früh", "Allgemein"}


def test_the_same_new_entry_of_both_versions_is_one(client, book, variant):
    ours, theirs = entry(book, "mara", first_chapter=2), entry(variant, "Mara")
    timeline.create_state(book, 2, StateCreate(entity_id=ours, location="Turm"))
    place = entry(book, "Turm", "place", aliases=["Mara der Turm"])
    entry(variant, "Turm")
    assert adopt(client, variant)["dropped"] == []
    assert rows(book, "SELECT entity_id FROM entity_states") == [(theirs,)]
    assert names(book) == {"Mara", "Turm", "Turm (2)"}
    assert bible.get_entity(book, place).name == "Turm (2)"


def test_appendix_and_lexicon_are_merged(client, book):
    a, b = entry(book, "A"), entry(book, "B")
    made = branch(client, book)
    late = entry(book, "Spät", first_chapter=4)
    new = entry(made, "Neu")
    appendix.store.save(book, StoredAppendix(texts={a: "O", b: "O", late: "O"}, excluded=[b, late]))
    appendix.store.save(made, StoredAppendix(texts={b: "V", new: "V"}, previously="Zuvor"))
    lexicon = {s: [Pronunciation(term=t, spoken=s) for t in ("Skarvik", s)] for s in (book, made)}
    audiobook.store.save(book, StoredAudiobook(lexicon=lexicon[book], narrator="Anna"))
    audiobook.store.save(made, StoredAudiobook(lexicon=lexicon[made], narrator="Ben"))
    adopt(client, made)
    stored = appendix.store.load(book)
    assert stored.texts == {a: "O", b: "V", new: "V"} and stored.excluded == [b]
    assert stored.previously == "Zuvor"
    merged = audiobook.store.load(book)
    assert {e.term: e.spoken for e in merged.lexicon} == {
        "Skarvik": made,
        book: book,
        made: made,
    }
    assert merged.narrator == "Anna"


def test_personas_ignored_findings_and_rejected_names_are_merged(client, book):
    def persona(slug: str, name: str) -> int:
        return personas.create_persona(slug, PersonaCreate(name=name)).id

    anna, gone = persona(book, "Anna"), persona(book, "Dora")
    made = branch(client, book)
    personas.update_persona(made, anna, PersonaUpdate(name="Anne"))
    personas.delete_persona(made, gone)
    persona(book, "Ben")
    persona(made, "Cleo")
    for slug in (book, made):
        add_rows(slug, "ignored_issues", {"issue_key": slug})
        add_rows(slug, "rejected_names", {"name_key": slug, "name": slug})
    adopt(client, made)
    assert {p.name for p in personas.list_personas(book)} == {"Anne", "Ben", "Cleo"}
    for table, key in (("ignored_issues", "issue_key"), ("rejected_names", "name_key")):
        assert {r[0] for r in rows(book, f"SELECT {key} FROM {table}")} == {book, made}


# --- Series ----------------------------------------------------------------------


def test_entries_of_adopted_chapters_join_the_series(client, series, project):
    slug = project["slug"]
    write_book(slug, ["Eins.", "Zwei."])
    moved, changed = entry(slug, "Jon"), entry(slug, "Tilda")
    made = branch(client, slug, 2)
    # The original moves entries of chapter 2 to the series
    old = entry(slug, "Nur im Alten", first_chapter=2)
    for entity_id in (moved, changed, old):
        series_bible.promote(series["slug"], slug, entity_id)
    bible.update_entity(made, changed, EntityUpdate(description="geändert"))
    timeline.create_state(made, 2, StateCreate(entity_id=moved, location="Hafen"))
    new = entry(made, "Neu", first_chapter=2)
    entry(made, "Offen", first_chapter=3)
    entry(made, "Vorschlag", first_chapter=2, status="proposed")
    texts = {moved: "Ein Fischer.", new: "Eine Fremde."}
    appendix.store.save(made, StoredAppendix(texts=texts, excluded=[new]))
    question = {"chapter": 2, "question": "?", "answer": "Ja.", "entity_id": new}
    add_rows(made, "chapter_questions", question)
    chapters.add_version(made, 2, "Anders.", "generated")
    chapters.mark_approved(made, 2, "S")

    answer = adopt(client, made)
    entries = {e.name: e.id for e in series_bible.list_entities(series["slug"])}
    assert set(entries) == {"Jon", "Tilda", "Nur im Alten", "Neu"}
    assert names(slug) == {"Mara Lindqvist", "Offen", "Vorschlag"}
    assert [s.entity_id for s in timeline.list_states(slug)] == [-entries["Jon"]]
    stored = appendix.store.load(slug)
    assert stored.texts == {-entries["Jon"]: "Ein Fischer.", -entries["Neu"]: "Eine Fremde."}
    assert stored.excluded == [-entries["Neu"]]
    assert rows(slug, "SELECT entity_id FROM chapter_questions") == [(-entries["Neu"],)]
    assert answer["joined"] == ["Tilda"] and answer["series_entries"] == ["Nur im Alten"]
    assert answer["dropped"] == answer["not_promoted"] == []


def test_an_entry_the_series_cannot_take_stays_in_the_book(client, series, project, monkeypatch):
    slug = project["slug"]
    write_book(slug, ["Eins."])
    made = branch(client, slug, 1)
    entry(made, "Neu", first_chapter=1)
    chapters.add_version(made, 1, "Anders.", "generated")
    chapters.mark_approved(made, 1, "S")

    def fail(*args):
        raise RuntimeError

    monkeypatch.setattr(series_bible, "promote_chapter", fail)
    assert adopt(client, made)["not_promoted"] == ["Neu"]
    assert names(slug) == {"Mara Lindqvist", "Neu"} and projects.stored(made) is None
