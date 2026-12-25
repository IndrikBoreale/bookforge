"""The author reopens, changes or deletes a chapter while Claude still reads it (#441): the
answer is about a text that is gone, so tracking, timeline and relationships drop it."""

import json

import pytest

from app.chapters import store as chapters
from app.chapters.models import ChapterCreate
from app.outline import tracking
from app.projects.db import connect
from app.relations import service as relations
from app.timeline import service as timeline
from tests.helpers.llm import FakeLLM
from tests.helpers.outline import approve_chapter
from tests.helpers.variants import add_rows, dump

NEW_TEXT = "Mara wirft den Schlüssel ins Meer."


@pytest.fixture
def slug(client, project) -> str:
    """Two approved chapters, two characters, a thread and a setup that chapter 2 closed."""
    slug = project["slug"]
    for name in ("Mara", "Jonas"):
        client.post(f"/api/projects/{slug}/bible", json={"type": "character", "name": name})
    for number in (1, 2):
        approve_chapter(slug, number)
    events = [
        {"chapter": 1, "kind": "opened", "note": "", "auto": False},
        {"chapter": 2, "kind": "resolved", "note": "", "auto": True},
    ]
    thread = {"title": "Signal", "status": "resolved", "events": json.dumps(events)}
    add_rows(slug, "plot_threads", thread)
    paid = {"status": "paid_off", "planted_chapter": 1, "resolved_chapter": 2}
    add_rows(slug, "setups", {"description": "Schlüssel", **paid})
    return slug


def _reopen(slug: str) -> None:
    chapters.reopen(slug, 2)


def _change(slug: str) -> None:
    """Reopened, changed and approved again, all within the call."""
    _reopen(slug)
    chapters.add_version(slug, 2, NEW_TEXT, "edited")
    chapters.mark_approved(slug, 2, "Neu")


def _delete(slug: str) -> None:
    _reopen(slug)
    chapters.delete_chapter(slug, 2)


def _rewrite(slug: str) -> None:
    """Deleted and written again: the same number, version and status as before."""
    _delete(slug)
    chapters.create_chapter(slug, ChapterCreate(title="Neu"))
    chapters.add_version(slug, 2, NEW_TEXT, "generated")
    chapters.mark_approved(slug, 2, "Neu")


TRACKING = {
    "thread_events": [{"thread_id": 1, "kind": "resolved", "note": "gelöst"}],
    "new_threads": [{"title": "Neuer Strang", "description": "", "note": ""}],
    "new_setups": [{"description": "Narbe", "payoff": "", "payoff_chapter": 0}],
    "payoffs": [{"setup_id": 1, "note": ""}],
}
STATE = {
    "name": "Mara",
    "location": "Hafen",
    "condition": "",
    "knowledge": "",
    "possessions": "",
    "relationships": "",
    "special": "",
}
TIMELINE = {"time_anchor": "Tag 9", "duration": "", "events": ["Sturm"], "states": [STATE]}
RELATIONS = {"relations": [{"a": "Mara", "b": "Jonas", "kind": "love", "label": ""}]}

# Hook after approval, a property of its own call's schema, the answer
HOOKS = {
    "tracking": (tracking.track_safely, "thread_events", TRACKING),
    "timeline": (timeline.propose_safely, "time_anchor", TIMELINE),
    "relations": (relations.propose_safely, "relations", RELATIONS),
}
MEANWHILE = {"reopened": _reopen, "changed": _change, "deleted": _delete, "rewritten": _rewrite}


def during_the_call(slug: str, key: str, answer: dict, change) -> list[list[str]]:
    """Installs a Claude in whose call `change` happens; the database right after that."""
    after: list[list[str]] = []

    def reply(call):
        change(slug)
        after.append(dump(slug))
        return answer

    FakeLLM({key: reply}, strict=True).install()
    return after


@pytest.mark.parametrize("change", MEANWHILE.values(), ids=MEANWHILE)
@pytest.mark.parametrize("hook", HOOKS.values(), ids=HOOKS)
def test_a_hook_drops_the_answer_for_a_text_that_is_gone(slug, hook, change):
    run, key, answer = hook
    after = during_the_call(slug, key, answer, change)
    run(slug, 2)
    assert [dump(slug)] == after


@pytest.mark.parametrize("hook", HOOKS.values(), ids=HOOKS)
def test_a_hook_stores_the_answer_for_an_unchanged_text(slug, hook):
    run, key, answer = hook
    after = during_the_call(slug, key, answer, lambda slug: None)
    run(slug, 2)
    assert len(after) == 1 and dump(slug) != after[0]


@pytest.mark.parametrize("hook", HOOKS.values(), ids=HOOKS)
def test_a_hook_asks_nothing_about_a_chapter_reopened_before_it_runs(slug, hook):
    """It would pay for an answer nobody may store."""
    run, _, _ = hook
    _reopen(slug)
    fake = FakeLLM(strict=True).install()
    before = dump(slug)
    run(slug, 2)
    assert fake.calls == [] and dump(slug) == before


@pytest.mark.parametrize(
    ("change", "status", "code"),
    [
        (_reopen, 409, "chapter.not_approved"),
        (_change, 409, "chapter.text_changed"),
        (_delete, 404, "chapter.not_found"),
        (_rewrite, 409, "chapter.text_changed"),
    ],
    ids=MEANWHILE,
)
def test_tracking_by_hand_says_why_nothing_was_stored(client, slug, change, status, code):
    after = during_the_call(slug, "thread_events", TRACKING, change)
    refused = client.post(f"/api/projects/{slug}/outline/track/2")
    assert (refused.status_code, refused.json()["detail"]["code"]) == (status, code)
    assert [dump(slug)] == after


def _anchors(slug: str) -> list[str]:
    with connect(slug) as conn:
        return [r["time_anchor"] for r in conn.execute("SELECT * FROM chapter_timeline")]


def _save(slug: str) -> None:
    chapters.add_version(slug, 2, NEW_TEXT, "edited")


@pytest.mark.parametrize("change", [lambda slug: None, _save], ids=["unchanged", "saved"])
def test_a_timeline_proposal_by_hand_needs_no_approval(client, slug, change):
    """The author asked for it, also for a draft and while going on writing."""
    _reopen(slug)
    during_the_call(slug, "time_anchor", TIMELINE, change)
    answer = client.post(f"/api/projects/{slug}/timeline/2/propose")
    assert answer.status_code == 200, answer.text
    assert _anchors(slug) == ["Tag 9"]


def test_a_timeline_proposal_by_hand_for_an_approved_chapter_survives_its_reopening(client, slug):
    during_the_call(slug, "time_anchor", TIMELINE, _reopen)
    assert client.post(f"/api/projects/{slug}/timeline/2/propose").status_code == 200
    assert _anchors(slug) == ["Tag 9"]


@pytest.mark.parametrize(
    ("change", "code"), [(_delete, "chapter.not_found"), (_rewrite, "chapter.text_changed")]
)
def test_a_timeline_proposal_by_hand_for_a_deleted_chapter_is_dropped(client, slug, change, code):
    after = during_the_call(slug, "time_anchor", TIMELINE, change)
    refused = client.post(f"/api/projects/{slug}/timeline/2/propose")
    assert refused.json()["detail"]["code"] == code
    assert [dump(slug)] == after
