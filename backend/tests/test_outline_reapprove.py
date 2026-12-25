"""Approving a chapter again (#444) judges the plot by the new text only: what the first text
did is taken back, what the author planned or confirmed stays."""

import pytest

from app.outline import store
from app.outline.models import SetupInput, SetupUpdate, ThreadEvent, ThreadInput, ThreadUpdate
from tests.helpers import outline
from tests.helpers.outline import approve_chapter, setup_states, thread_states, track_answer
from tests.helpers.variants import branch
from tests.workflow import accept

claude = outline.claude


@pytest.fixture
def book(client, project, claude) -> str:
    """Two approved chapters; the tests track the second one."""
    for number in (1, 2):
        approve_chapter(project["slug"], number)
    return project["slug"]


def thread(slug: str, title: str, *events: tuple[int, str, bool], **values) -> int:
    items = [ThreadEvent(chapter=c, kind=k, auto=auto) for c, k, auto in events]
    return store.create_thread(slug, ThreadInput(title=title, events=items, **values)).id


def setup(slug: str, description: str, **values) -> int:
    return store.create_setup(slug, SetupInput(description=description, **values)).id


def track(client, claude, slug: str, number: int = 2, **answer) -> str:
    """What Claude reads from the chapter's text; returns the prompt."""
    claude.track = track_answer(**answer)
    assert client.post(f"/api/projects/{slug}/outline/track/{number}").status_code == 200
    return claude.calls[-1]["prompt"]


def approve_again(client, claude, slug: str, **answer) -> str:
    """Reopens and approves chapter 2; returns the prompt of the approval's shared call."""
    claude.track = track_answer(**answer)
    assert client.post(f"/api/projects/{slug}/chapters/2/reopen").status_code == 200
    assert accept(client, slug, 2).status_code == 200
    return claude.calls[-1]["prompt"]


@pytest.mark.parametrize("again", [track, approve_again])
def test_a_setup_is_open_again_until_the_new_text_pays_it_off(client, claude, book, again):
    key = setup(book, "Schlüssel", planted_chapter=1)
    payoff = {"payoffs": [{"setup_id": key, "note": "Truhe offen"}]}
    track(client, claude, book, **payoff)
    assert setup_states(book) == {"Schlüssel": ("paid_off", 2)}

    # Claude is asked about it although it still counts as paid off when the prompt is built
    assert f"[{key}] Schlüssel" in again(client, claude, book, **payoff)
    assert setup_states(book) == {"Schlüssel": ("paid_off", 2)}

    assert f"[{key}] Schlüssel" in again(client, claude, book)
    assert setup_states(book) == {"Schlüssel": ("planted", None)}


def test_setups_of_other_chapters_and_dropped_ones_stay_as_they_are(client, claude, book):
    approve_chapter(book, 3)
    setup(book, "In 1", planted_chapter=1, status="paid_off", resolved_chapter=1)
    setup(book, "In 3", planted_chapter=1, status="paid_off", resolved_chapter=3)
    setup(book, "Ohne Kapitel", planted_chapter=1, status="paid_off")
    dropped = setup(book, "Verworfen", planted_chapter=1)
    track(client, claude, book, payoffs=[{"setup_id": dropped, "note": ""}])
    store.update_setup(book, dropped, SetupUpdate(status="dropped"))

    prompt = track(client, claude, book)
    assert "Verworfen" not in prompt and "In 1" not in prompt and "In 3" not in prompt
    assert setup_states(book) == {
        "In 1": ("paid_off", 1),
        "In 3": ("paid_off", 3),
        "Ohne Kapitel": ("paid_off", None),
        "Verworfen": ("dropped", None),
    }


@pytest.mark.parametrize("again", [track, approve_again])
def test_a_planned_thread_proposal_survives(client, claude, book, again):
    planned = thread(book, "Geplant", proposed=True, planned_open_chapter=2)
    develops = [{"thread_id": planned, "kind": "developed", "note": "Morse"}]
    track(client, claude, book, thread_events=develops)
    assert thread_states(book) == {"Geplant": ("developed", [2])}

    assert f"[{planned}] **Geplant" in again(client, claude, book)
    assert thread_states(book) == {"Geplant": ("opened", [])}
    assert store.get_thread(book, planned).proposed


def test_only_proposals_that_this_text_opened_go(client, claude, book):
    """A thread opened in chapter 1 or by the author's own event is not from this text."""
    new = {"title": "Aus dem Text", "description": "", "note": ""}
    track(client, claude, book, new_threads=[new])
    opened = store.list_threads(book)[0].id
    belongs = setup(book, "Ring", planted_chapter=1, thread_id=opened)
    thread(book, "Aus 1", (1, "opened", True), (2, "developed", True), proposed=True)
    thread(book, "Von Hand", (2, "opened", False), (2, "developed", True), proposed=True)

    prompt = track(client, claude, book)
    assert "Aus dem Text" not in prompt and "Aus 1" in prompt and "Von Hand" in prompt
    assert thread_states(book) == {"Aus 1": ("opened", [1]), "Von Hand": ("opened", [2])}
    assert store.get_setup(book, belongs).thread_id is None


def test_a_confirmed_thread_and_later_chapters_keep_their_events(client, claude, book):
    """A chapter in the middle can be tracked again, for example after a logic fix."""
    approve_chapter(book, 3)
    new = {"title": "Bestätigt", "description": "", "note": ""}
    track(client, claude, book, new_threads=[new])
    confirmed = store.list_threads(book)[0].id
    store.update_thread(book, confirmed, ThreadUpdate(proposed=False))
    track(
        client,
        claude,
        book,
        3,
        thread_events=[{"thread_id": confirmed, "kind": "resolved", "note": ""}],
    )
    track(client, claude, book)
    assert thread_states(book) == {"Bestätigt": ("resolved", [3])}


def test_the_text_replaces_every_setup_proposal_of_its_chapter(client, claude, book):
    """Claude does not see what was planned for this chapter and reports it in its own words:
    keeping an unconfirmed plan as well would list the same setup twice."""
    setup(book, "Der Kompass zeigt falsch", planted_chapter=2, proposed=True)
    setup(book, "Vom Autor", planted_chapter=2)
    setup(book, "Für Kapitel 3", planted_chapter=3, proposed=True)
    read = {"description": "Der Kompass spielt verrückt", "payoff": "", "payoff_chapter": 0}
    track(client, claude, book, new_setups=[read])
    kept = {"Vom Autor", "Für Kapitel 3"}
    assert set(setup_states(book)) == {"Der Kompass spielt verrückt", *kept}
    track(client, claude, book)
    assert set(setup_states(book)) == kept


def test_a_setup_moved_into_the_chapter_that_paid_it_off_is_asked_about(client, claude, book):
    """Whatever is reopened must be in the prompt, or no text could ever pay it off again."""
    key = setup(book, "Schlüssel", planted_chapter=1)
    payoff = {"payoffs": [{"setup_id": key, "note": ""}]}
    track(client, claude, book, **payoff)
    store.update_setup(book, key, SetupUpdate(planted_chapter=2))
    assert f"[{key}] Schlüssel" in track(client, claude, book, **payoff)
    assert setup_states(book) == {"Schlüssel": ("paid_off", 2)}


def test_a_proposal_planted_and_paid_off_in_the_chapter_goes_quietly(client, claude, book):
    paid = {"status": "paid_off", "resolved_chapter": 2, "proposed": True}
    key = setup(book, "Schlüssel", planted_chapter=2, **paid)
    prompt = track(client, claude, book, payoffs=[{"setup_id": key, "note": ""}])
    assert "Schlüssel" not in prompt.split("K2")[0]
    assert setup_states(book) == {}


def test_a_thread_proposal_that_a_later_chapter_went_on_with_stays(client, claude, book):
    """Not confirmed yet, but what chapter 3 did must not go with the old text of chapter 2."""
    approve_chapter(book, 3)
    signal, short = ({"title": t, "description": "", "note": ""} for t in ("Signal", "Kurz"))
    track(client, claude, book, new_threads=[signal, short])
    found = {th.title: th.id for th in store.list_threads(book)}
    resolves = {"thread_id": found["Signal"], "kind": "resolved", "note": "Morse"}
    track(client, claude, book, 3, thread_events=[resolves])

    # Claude sees that it is known; reported as opened, there is still one
    # The prompt asks for known threads that are not opened yet by that name
    prompt = track(client, claude, book, new_threads=[signal])
    line = "**Signal (noch nicht eröffnet, kommt erst ab Kapitel 3 vor)** (Vorschlag)"
    assert f"[{found['Signal']}] {line}" in prompt
    assert "Kurz" not in prompt
    for _ in range(2):
        assert thread_states(book) == {"Signal": ("resolved", [2, 3])}
        track(client, claude, book, new_threads=[signal])
    # The new text no longer opens it
    track(client, claude, book)
    assert thread_states(book) == {"Signal": ("resolved", [3])}
    assert store.get_thread(book, found["Signal"]).proposed


def test_a_thread_is_only_called_not_opened_where_this_text_could_open_it(client, claude, book):
    approve_chapter(book, 3)
    thread(book, "Aus 1", (1, "developed", True), (3, "resolved", True))
    thread(book, "Von Hand", (2, "opened", False), (3, "developed", True))
    thread(book, "Geplant in 1", (3, "developed", True), planned_open_chapter=1)
    thread(book, "Geplant in 2", (3, "developed", True), planned_open_chapter=2)
    prompt = track(client, claude, book)
    assert "**Aus 1 (eröffnet, seit Kapitel 1)**" in prompt
    assert "**Von Hand (eröffnet, seit Kapitel 2)**" in prompt
    assert "**Geplant in 1 (eröffnet, seit Kapitel 3)**" in prompt
    assert "**Geplant in 2 (noch nicht eröffnet, kommt erst ab Kapitel 3 vor)**" in prompt


@pytest.mark.parametrize("gone", ["tracked again", "deleted", "branched"])
def test_a_thread_proposal_goes_with_the_last_text_that_mentions_it(client, claude, book, gone):
    """Without its opening it must not look like one planned from the script."""
    approve_chapter(book, 3)
    signal = {"title": "Signal", "description": "", "note": ""}
    track(client, claude, book, new_threads=[signal])
    develops = {"thread_id": store.list_threads(book)[0].id, "kind": "developed", "note": ""}
    track(client, claude, book, 3, thread_events=[develops])
    track(client, claude, book)
    assert thread_states(book) == {"Signal": ("developed", [3])}
    slug = book
    if gone == "tracked again":
        track(client, claude, book, 3)
    elif gone == "deleted":
        client.post(f"/api/projects/{book}/chapters/3/reopen")
        assert client.delete(f"/api/projects/{book}/chapters/3").status_code == 204
    else:
        slug = branch(client, book, 3)
    assert thread_states(slug) == {}
    if slug == book:
        track(client, claude, book, new_threads=[signal])
        assert thread_states(book) == {"Signal": ("opened", [2])}


def test_a_setup_proposal_that_a_later_chapter_paid_off_stays(client, claude, book):
    approve_chapter(book, 3)
    scar, ring = ({"description": d, "payoff": "", "payoff_chapter": 0} for d in ("Narbe", "Ring"))
    track(client, claude, book, new_setups=[scar, ring])
    paid = {s.description: s.id for s in store.list_setups(book)}["Narbe"]
    track(client, claude, book, 3, payoffs=[{"setup_id": paid, "note": ""}])
    setup(book, "Vom Autor", planted_chapter=2)

    prompt = track(client, claude, book, new_setups=[scar, ring])
    # Known, so that it is not proposed twice, but not open: without an ID to pay it off
    known = prompt.split("In diesem Kapitel bereits erfasste Vorausdeutungen")[1].split("##")[0]
    assert "- Narbe" in known and "- Vom Autor" in known and "Ring" not in known
    assert f"[{paid}]" not in prompt
    texts = sorted(s.description for s in store.list_setups(book))
    assert texts == ["Narbe", "Ring", "Vom Autor"]
    assert setup_states(book)["Narbe"] == ("paid_off", 3)
    # Without other chapters' share the proposals follow the new text
    track(client, claude, book)
    assert set(setup_states(book)) == {"Narbe", "Vom Autor"}
