"""The chapters before the branch belong to the original (M31): a variant changes none of
them, by whatever way, and spends nothing on trying."""

import pytest

from app.autofix import queue
from app.autofix.propose import prepare
from app.chapters import issues
from app.errors import AppError
from app.outline import generate
from app.outline import store as outline
from app.outline.models import OutlineEntryInput
from app.projects.db import connect
from app.relations import store as relations
from app.relations.models import RelationInput
from app.timeline import store as timeline
from app.timeline.models import TimelineUpdate
from app.variants import shared
from tests.helpers.chapters import sse
from tests.helpers.llm import FakeLLM
from tests.helpers.series import write_book
from tests.helpers.variants import rows


@pytest.fixture
def variant(client, book):
    """Branch at chapter 3; chapter 3 has a text of its own again."""
    entry = {"type": "character", "name": "Jonas"}
    client.post(f"/api/projects/{book}/bible", json=entry)
    outline.save_outline(book, [OutlineEntryInput(title=f"Plan {n}") for n in range(1, 5)])
    write_book(book, ["Mara wacht.", "Mara wartet.", "Mara geht."])
    timeline.set_entry(book, 1, TimelineUpdate(time_anchor="Abend"))
    a, b = (e["id"] for e in client.get(f"/api/projects/{book}/bible").json())
    relations.create(book, RelationInput(a_id=a, b_id=b, kind="friendship", chapter=1))
    data = {"title": "V", "branch_from": 3}
    slug = client.post(f"/api/projects/{book}/variants", json=data).json()["slug"]
    from app.chapters import store

    store.add_version(slug, 3, "Mara flieht.", "generated")
    return slug


def fingerprints(slug):
    with connect(slug) as conn:
        return shared.fingerprints(conn, 3)


def test_every_way_in_is_locked(client, variant):
    before, llm = fingerprints(variant), FakeLLM({}).install()
    base = f"/api/projects/{variant}"
    c, tl = f"{base}/chapters/2", f"{base}/timeline"
    [(relation, a, b)] = rows(variant, "SELECT id, a_id, b_id FROM relations")
    responses = [
        client.post(f"{c}/reopen"),
        client.patch(c, json={"title": "Neu"}),
        client.put(f"{c}/content", json={"content": "Neu"}),
        client.delete(c),
        client.post(f"{c}/extract-entities"),
        client.post(f"{base}/outline/track/2"),
        client.put(f"{tl}/1", json={"time_anchor": "Morgen"}),
        client.delete(f"{tl}/1"),
        client.post(f"{tl}/1/propose"),
        client.post(f"{tl}/1/confirm"),
        client.post(f"{tl}/1/states", json={"entity_id": a, "location": "Hafen"}),
        client.patch(f"{base}/relations/{relation}", json={"chapter": 3}),
        client.delete(f"{base}/relations/{relation}"),
        client.post(f"{base}/relations", json={"a_id": a, "b_id": b, "kind": "love", "chapter": 2}),
    ]
    codes = [r.json()["detail"]["code"] for r in responses]
    assert codes == ["variants.before_branch"] * len(responses)
    assert responses[0].json()["detail"]["params"] == {"number": 2, "start": 3}
    [event] = sse(client.post(f"{c}/expand"))
    assert event["code"] == "variants.before_branch"
    assert fingerprints(variant) == before and llm.calls == []


def test_the_new_turn_stays_open(client, variant):
    base = f"/api/projects/{variant}"
    assert client.put(f"{base}/timeline/3", json={"time_anchor": "Nacht"}).status_code == 200
    response = client.put(f"{base}/chapters/3/content", json={"content": "Neu"})
    assert response.status_code == 200, response.text


def test_original_is_not_locked(client, book, variant):
    response = client.put(f"/api/projects/{book}/timeline/1", json={"time_anchor": "Früh"})
    assert response.status_code == 200


def test_outline_entries_stay_in_place(client, variant):
    path = f"/api/projects/{variant}/outline"

    def save(entries):
        return client.put(path, json={"entries": entries})

    def loaded():
        entries = client.get(path).json()["entries"]
        return [{**e, "source": e["number"]} for e in entries]

    one, two, three, four = loaded()
    for wrong in (
        [two, one, three, four],
        [one, three, two, four],
        [one, {"title": "Neu"}, two, three, four],
        [{**one, "goal": "Anders"}, two, three, four],
        [one],
        [{**one, "source": None}, two, three, four],
    ):
        response = save(wrong)
        assert response.status_code == 409, wrong
        assert response.json()["detail"]["code"] == "variants.before_branch"
    assert save([one, two, {"title": "Neu"}, four, three]).status_code == 200
    assert [e["title"] for e in loaded()] == ["Plan 1", "Plan 2", "Neu", "Plan 4", "Plan 3"]


def test_generated_outline_keeps_the_shared_entries(variant):
    chapter = {"goal": "", "events": "", "pov": "", "target_words": 0}
    answer = {
        "chapters": [{"title": f"Claude {n}", "number": n, **chapter} for n in range(1, 6)],
        "threads": [],
        "setups": [],
    }
    FakeLLM({"chapters": answer}).install()
    before = fingerprints(variant)
    generate.generate_outline(variant)
    titles = [e.title for e in outline.get_outline(variant).entries]
    assert titles == ["Plan 1", "Plan 2", "Claude 3", "Claude 4", "Claude 5"]
    assert fingerprints(variant) == before


def test_search_and_rename_change_the_new_turn_only(client, variant):
    before = fingerprints(variant)
    data = {"query": "Mara", "replacement": "Mira", "chapters": [1, 2, 3]}
    result = client.post(f"/api/projects/{variant}/search/replace", json=data).json()
    assert result["chapters"] == [3]
    client.put(f"/api/projects/{variant}/chapters/3/content", json={"content": "Mara flieht."})
    client.patch(f"/api/projects/{variant}/chapters/3", json={"brief": "Mara"})
    entity = next(
        e for e in client.get(f"/api/projects/{variant}/bible").json() if "Mara" in e["aliases"]
    )
    client.patch(
        f"/api/projects/{variant}/bible/{entity['id']}", json={"name": "Mara", "aliases": []}
    )
    result = client.post(
        f"/api/projects/{variant}/bible/{entity['id']}/rename", json={"new_name": "Mira"}
    )
    assert result.json()["chapters"] == [3], result.text
    assert fingerprints(variant) == before
    assert (
        rows(variant, "SELECT summary FROM chapters WHERE number < 3 AND summary LIKE '%Mira%'")
        == []
    )


def test_fixes_touch_the_new_turn_only(variant, monkeypatch):
    from app.autofix import propose
    from app.autofix.models import Passage

    def add(*chapters):
        return issues.add_issue(
            variant, "review", list(chapters), "logic", "high", "", "x", "", f"fp{chapters}"
        )

    old, both = add(1, 2), add(2, 3)
    assert queue.candidates(variant) == [both.id]
    with pytest.raises(AppError) as error:
        prepare(variant, old.id)
    assert error.value.detail["code"] == "variants.before_branch"

    passages = [
        Passage(id=f"p{n}", chapter=n, start=0, end=4, text="Mara", quote="Mara") for n in (2, 3)
    ]
    monkeypatch.setattr(propose, "locate", lambda *args: (passages, {2: 1, 3: 1}))
    _, _, found, bases = prepare(variant, both.id)
    assert [p.chapter for p in found] == [3] and bases == {3: 1}


def test_proposals_for_shared_chapters_are_left_out(client, variant):
    [(a, b)] = rows(variant, "SELECT a_id, b_id FROM relations")
    items = [
        RelationInput(a_id=a, b_id=b, kind=kind, chapter=n, proposed=True)
        for kind, n in (("enmity", 2), ("love", 3))
    ]
    assert relations.replace_proposals(variant, items) == 1
    assert [r.chapter for r in relations.list_relations(variant)] == [1, 3]
    assert not timeline.propose_entry(variant, 2, TimelineUpdate(time_anchor="Mittag"))
    assert timeline.get_entry(variant, 2) is None
