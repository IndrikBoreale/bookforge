"""Deleting a chapter takes back what its approval recorded for the plot (#423): threads it
resolved and setups it paid off are open again, its unconfirmed proposals go. What the author
entered, confirmed or planned from the script stays."""

import importlib
import json

import pytest

from app.chapters import store as chapters
from app.outline import store
from app.outline.models import OutlineEntryInput, SetupInput, SetupUpdate, ThreadInput, ThreadUpdate
from app.projects.db import connect
from tests.helpers import outline
from tests.helpers.outline import approve_chapter, track_answer
from tests.helpers.outline import setup_states as setups
from tests.helpers.outline import thread_states as threads
from tests.helpers.variants import add_rows, adopt, branch, rows
from tests.workflow import accept

claude = outline.claude
threads_step = importlib.import_module("app.migrations.project_db.202612251612_tracked_threads")
step = importlib.import_module("app.migrations.project_db.202612241310_tracked_setups")


@pytest.fixture
def book(client, project, claude) -> str:
    """One approved chapter; the tests write the second one."""
    approve_chapter(project["slug"], 1)
    return project["slug"]


def event(chapter: int, kind: str) -> dict:
    return {"chapter": chapter, "kind": kind, "auto": True}


def thread(slug: str, title: str, *events: dict, **values) -> int:
    return store.create_thread(slug, ThreadInput(title=title, events=events, **values)).id


def setup(slug: str, description: str, **values) -> int:
    return store.create_setup(slug, SetupInput(description=description, **values)).id


def happens(thread_id: int, kind: str) -> dict:
    return {"thread_id": thread_id, "kind": kind, "note": "In Kapitel 2"}


def write(client, claude, slug: str, number: int = 2, **track) -> None:
    """Writes and approves the chapter; `track` is what Claude reads from its text."""
    claude.track = track_answer(**track)
    approve = f"/api/projects/{slug}/chapters"
    assert client.post(approve, json={"title": "Zwei"}).status_code == 201
    chapters.add_version(slug, number, "Mara öffnet die Truhe.", "generated")
    assert accept(client, slug, number).status_code == 200


def delete(client, slug: str, number: int = 2) -> None:
    url = f"/api/projects/{slug}/chapters/{number}"
    if chapters.get_chapter(slug, number).status == "approved":
        assert client.post(f"{url}/reopen").status_code == 200
    assert client.delete(url).status_code == 204


def test_a_new_text_is_judged_anew(client, claude, book):
    signal = thread(book, "Signal", event(1, "opened"))
    key = setup(book, "Schlüssel", planted_chapter=1)
    closes = {
        "thread_events": [happens(signal, "resolved")],
        "payoffs": [{"setup_id": key, "note": "Truhe offen"}],
    }
    write(client, claude, book, **closes)
    closed = threads(book), setups(book)
    assert closed == ({"Signal": ("resolved", [1, 2])}, {"Schlüssel": ("paid_off", 2)})

    delete(client, book)
    is_open = {"Signal": ("opened", [1])}, {"Schlüssel": ("planted", None)}
    assert (threads(book), setups(book)) == is_open

    # The new text does neither: both stay open, and Claude was asked about both
    write(client, claude, book)
    assert (threads(book), setups(book)) == is_open
    assert "Schlüssel" in claude.calls[-1]["prompt"] and "Signal" in claude.calls[-1]["prompt"]

    delete(client, book)
    write(client, claude, book, **closes)
    assert (threads(book), setups(book)) == closed


def test_proposals_of_the_deleted_text_go_and_confirmed_ones_stay(client, claude, book):
    def new(title: str) -> dict:
        return {"title": title, "description": "", "note": ""}

    def planted(description: str) -> dict:
        return {"description": description, "payoff": "", "payoff_chapter": 0}

    write(
        client,
        claude,
        book,
        new_threads=[new("Offen"), new("Bestätigt")],
        new_setups=[planted("Narbe"), planted("Ring")],
    )
    by_title = {t.title: t.id for t in store.list_threads(book)}
    by_text = {s.description: s.id for s in store.list_setups(book)}
    store.update_thread(book, by_title["Bestätigt"], ThreadUpdate(proposed=False))
    store.update_setup(
        book, by_text["Ring"], SetupUpdate(proposed=False, thread_id=by_title["Offen"])
    )

    delete(client, book)
    assert threads(book) == {"Bestätigt": ("opened", [])}
    assert setups(book) == {"Ring": ("planted", None)}
    # The thread it belonged to was a proposal and is gone
    assert store.list_setups(book)[0].thread_id is None


def test_the_plan_from_the_script_stays(client, claude, book):
    """Its proposals name chapters too, but no text; the text can only develop them."""
    planned = thread(book, "Geplant", proposed=True, planned_open_chapter=2)
    setup(book, "Für Kapitel 3", planted_chapter=3, proposed=True)
    setup(book, "Flexibel", proposed=True)
    by_hand = {"chapter": 2, "kind": "opened"}  # An event without `auto`, from the API
    thread(book, "Mit Ereignis", by_hand, proposed=True)
    write(client, claude, book, thread_events=[happens(planned, "developed")])
    delete(client, book)
    assert threads(book) == {"Geplant": ("opened", []), "Mit Ereignis": ("opened", [])}
    assert set(setups(book)) == {"Für Kapitel 3", "Flexibel"}


@pytest.mark.parametrize("written", [False, True])
def test_a_chapter_that_was_never_approved_leaves_the_plan_alone(client, book, written):
    thread(book, "Geplant", proposed=True, planned_open_chapter=2)
    setup(book, "Für Kapitel 2", planted_chapter=2, proposed=True)
    client.post(f"/api/projects/{book}/chapters", json={"title": "Zwei"})
    if written:
        chapters.add_version(book, 2, "Ein Entwurf.", "generated")
    before = store.list_threads(book), store.list_setups(book)
    delete(client, book)
    assert (store.list_threads(book), store.list_setups(book)) == before


def test_an_empty_chapter_takes_nothing_of_another_one(client, claude, project):
    """A new outline entry before a written chapter moves the numbers of threads and setups,
    but not the chapter: what chapter 1 did now stands at 2."""
    slug = project["slug"]
    store.save_outline(slug, [OutlineEntryInput(title="Eins")])
    signal = thread(slug, "Signal")
    track = {"new_setups": [{"description": "Narbe", "payoff": "", "payoff_chapter": 0}]}
    write(client, claude, slug, 1, thread_events=[happens(signal, "resolved")], **track)
    entries = [{"title": "Neu"}, {"title": "Eins", "source": 1}]
    client.put(f"/api/projects/{slug}/outline", json={"entries": entries})
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Leer"})
    before = store.list_threads(slug), store.list_setups(slug)
    assert before[0][0].events[0].chapter == before[1][0].planted_chapter == 2
    delete(client, slug)
    assert (store.list_threads(slug), store.list_setups(slug)) == before


def test_a_proposal_moved_to_a_later_chapter_stays(client, claude, book):
    write(client, claude, book, new_setups=[{"description": "Narbe", "payoff": ""}])
    store.update_setup(book, store.list_setups(book)[0].id, SetupUpdate(planted_chapter=3))
    delete(client, book)
    assert set(setups(book)) == {"Narbe"}


def test_adopting_a_variant_does_not_close_the_setup_again(client, claude, book):
    """Adoption sees by `updated_at` what the original changed since the branch."""
    key = setup(book, "Schlüssel", planted_chapter=1)
    write(client, claude, book, payoffs=[{"setup_id": key, "note": ""}])
    variant = branch(client, book, 3)
    delete(client, book)
    write(client, claude, book)
    adopt(client, variant)
    assert setups(book) == {"Schlüssel": ("planted", None)}


def test_a_plan_made_after_reopening_stays(client, claude, book):
    """Reopened, the chapter is planned again: proposals for it are not from its text."""
    write(client, claude, book, new_setups=[{"description": "Narbe", "payoff": ""}])
    client.post(f"/api/projects/{book}/chapters/2/reopen")
    setup(book, "Aus dem Script", planted_chapter=2, proposed=True)
    delete(client, book)
    assert set(setups(book)) == {"Aus dem Script"}


def test_a_status_set_by_hand_stays(client, claude, book):
    closed = thread(book, "Von Hand beendet", event(1, "opened"))
    again = thread(book, "Wieder offen", event(1, "resolved"), status="opened")
    dropped, paid = (setup(book, t, planted_chapter=1) for t in ("Verworfen", "Eingelöst"))
    reopened = setup(book, "Doch nicht", planted_chapter=1)
    store.update_thread(book, closed, ThreadUpdate(status="resolved"))
    store.update_setup(book, paid, SetupUpdate(status="paid_off"))
    write(
        client,
        claude,
        book,
        thread_events=[happens(closed, "developed"), happens(again, "developed")],
        payoffs=[{"setup_id": i, "note": ""} for i in (dropped, reopened)],
    )
    store.update_setup(book, dropped, SetupUpdate(status="dropped"))
    store.update_setup(book, reopened, SetupUpdate(status="planted"))

    delete(client, book)
    assert threads(book) == {
        "Von Hand beendet": ("resolved", [1]),
        # Not "resolved", which its remaining event says and the author took back
        "Wieder offen": ("developed", [1]),
    }
    assert setups(book) == {
        "Verworfen": ("dropped", None),
        "Eingelöst": ("paid_off", None),
        "Doch nicht": ("planted", None),
    }


def test_a_chapter_approved_twice_leaves_no_status_behind(client, claude, book):
    """The second text no longer resolves the thread. Its status must not look set by hand."""
    signal = thread(book, "Signal", event(1, "opened"))
    by_hand = thread(book, "Von Hand", event(1, "opened"), status="resolved")
    write(client, claude, book, thread_events=[happens(signal, "resolved")])
    client.post(f"/api/projects/{book}/chapters/2/reopen")
    claude.track = track_answer(thread_events=[happens(i, "developed") for i in (signal, by_hand)])
    assert accept(client, book, 2).status_code == 200
    both = [1, 2]
    assert threads(book) == {"Signal": ("developed", both), "Von Hand": ("resolved", both)}
    delete(client, book)
    assert threads(book) == {"Signal": ("opened", [1]), "Von Hand": ("resolved", [1])}


def test_only_what_the_chapter_did_changes(client, claude, book):
    thread(book, "Fertig", event(1, "opened"), event(1, "resolved"), status="resolved")
    thread(book, "Vorschlag aus 1", event(1, "opened"), proposed=True)
    setup(book, "Eins", planted_chapter=1, status="paid_off", resolved_chapter=1)
    setup(book, "Zwei", planted_chapter=1, proposed=True)
    write(client, claude, book)
    before = store.list_threads(book), store.list_setups(book)
    delete(client, book)
    assert (store.list_threads(book), store.list_setups(book)) == before


def test_existing_proposals_count_as_read_from_an_approved_text(book):
    add_rows(
        book,
        "setups",
        *(
            {"description": f"{kind} {n}", "planted_chapter": n, "proposed": kind == "Vorschlag"}
            for n in (1, 2)
            for kind in ("Vorschlag", "Bestätigt")
        ),
    )
    with connect(book) as conn:
        step.up(conn)
    assert rows(book, "SELECT description FROM setups WHERE tracked") == [("Vorschlag 1",)]


def test_existing_thread_proposals_count_as_read_from_a_text_that_opened_them(book):
    def of(title: str, *events: dict, proposed: int = 1) -> dict:
        return {"title": title, "proposed": proposed, "events": json.dumps(events)}

    by_hand = {"chapter": 1, "kind": "opened", "auto": False}
    add_rows(
        book,
        "plot_threads",
        of("Aus dem Text", event(1, "opened"), event(2, "developed")),
        of("Geplant"),
        of("Geplant und entwickelt", event(2, "developed")),
        of("Von Hand", by_hand),
        of("Bestätigt", event(1, "opened"), proposed=0),
    )
    with connect(book) as conn:
        threads_step.up(conn)
    assert rows(book, "SELECT title FROM plot_threads WHERE tracked") == [("Aus dem Text",)]
