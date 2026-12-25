"""Relationship graph and places: entries per chapter, proposals by Claude, series moves."""

import pytest

from app.chapters import store as chapters
from app.projects.db import connect
from app.relations import service, store
from app.relations.models import BookRelations, ProposedRelations, RelationInput
from tests.helpers.book import make_book
from tests.helpers.chapters import draft
from tests.helpers.llm import FakeLLM
from tests.workflow import accept

TEXTS = [
    ("Eins", "Mara ging durch Skarvik. In Skarvik lebte Jonas."),
    ("Zwei", "Skarviks Hafen lag still."),
]

KINDS = ("love", "enmity", "friendship", "rivalry")


@pytest.fixture
def slug(client, project):
    make_book(client, project["slug"], TEXTS)
    return project["slug"]


def _entity(client, slug, name, type="character", **data):
    body = {"type": type, "name": name, **data}
    return client.post(f"/api/projects/{slug}/bible", json=body).json()["id"]


def _people(client, slug):
    return [_entity(client, slug, n) for n in ("Mara", "Jonas", "Tove")]


def _add(client, slug, a, b, kind="friendship", **data):
    body = {"a_id": a, "b_id": b, "kind": kind, **data}
    return client.post(f"/api/projects/{slug}/relations", json=body)


def _overview(client, slug):
    return client.get(f"/api/projects/{slug}/relations").json()


def _item(a, b, kind, chapter=1):
    return RelationInput(a_id=a, b_id=b, kind=kind, chapter=chapter, proposed=True)


def test_relations_change_from_chapter_to_chapter(client, slug):
    mara, jonas, tove = _people(client, slug)
    first = _add(client, slug, mara, jonas, label="kennt ihn seit der Schule").json()
    assert _add(client, slug, jonas, mara, "enmity", chapter=2).status_code == 201
    # One entry per pair and chapter, whichever character comes first
    again = _add(client, slug, jonas, mara, "love")
    assert again.json()["detail"]["code"] == "relations.exists"
    for a, b in ((mara, mara), (mara, 999)):
        assert _add(client, slug, a, b).json()["detail"]["code"] == "relations.two_characters"

    url = f"/api/projects/{slug}/relations/{first['id']}"
    assert client.patch(url, json={"kind": "love"}).json()["label"] == "kennt ihn seit der Schule"
    assert client.patch(url, json={"chapter": 2}).status_code == 409
    data = _overview(client, slug)
    assert [(r["kind"], r["chapter"]) for r in data["relations"]] == [("love", 1), ("enmity", 2)]
    assert [c["name"] for c in data["characters"]] == ["Jonas", "Mara", "Tove"]
    assert client.delete(url).status_code == 204
    client.delete(f"/api/projects/{slug}/bible/{jonas}")
    assert _overview(client, slug)["relations"] == []
    assert tove


def test_places_with_their_chapters(client, slug):
    _entity(client, slug, "Skarvik", "place", description="Ein Hafen.")
    _entity(client, slug, "Atlantis", "place")
    _entity(client, slug, "Nebelburg", "place", status="proposed")
    places = _overview(client, slug)["places"]
    # The genitive counts; a place the book never names comes last
    assert [(p["name"], p["mentions"]) for p in places] == [
        ("Skarvik", {"1": 2, "2": 1}),
        ("Atlantis", {}),
    ]


def test_proposals_only_tell_what_is_new(client, slug):
    mara, jonas, tove = _people(client, slug)
    _add(client, slug, mara, jonas, "friendship")
    items = [
        _item(jonas, mara, "friendship", 2),  # nothing new
        _item(mara, jonas, "ended", 1),  # the author's entry of that chapter stays
        _item(mara, tove, "ended", 1),  # nothing that could end
        _item(mara, tove, "rivalry", 2),
    ]
    assert store.replace_proposals(slug, items) == 1
    assert store.replace_proposals(slug, items) == 1
    assert [(r.kind, r.proposed) for r in store.list_relations(slug)] == [
        ("friendship", False),
        ("rivalry", True),
    ]
    # Another chapter's proposals stay
    store.replace_proposals(slug, [], chapter=1)
    assert len(store.list_relations(slug)) == 2


def test_suggest_for_a_written_book(client, slug):
    fake = FakeLLM(strict=True)
    fake.install()
    url = f"/api/projects/{slug}/relations/suggest"
    assert client.post(url).json()["detail"]["code"] == "relations.two_characters"
    mara, jonas, _tove = _people(client, slug)
    found = [
        {"a": "mara", "b": "Jonas", "kind": "love", "label": " verliebt ", "chapter": 1},
        {"a": "Mara", "b": "Jonas", "kind": "enmity", "label": "", "chapter": 2},
        {"a": "Mara", "b": "Jonas", "kind": "love", "label": "", "chapter": 9},
        {"a": "Mara", "b": "Unbekannt", "kind": "love", "label": "", "chapter": 1},
    ]
    fake.answers[BookRelations] = {"relations": found}
    data = client.post(url).json()
    assert [(r["kind"], r["label"], r["chapter"], r["proposed"]) for r in data["relations"]] == [
        ("love", "verliebt", 1, True),
        ("enmity", "", 2, True),
    ]
    assert (data["relations"][0]["a_id"], data["relations"][0]["b_id"]) == (mara, jonas)
    assert len(fake.calls) == 1 and "Zusammenfassung 2" in fake.calls[0]["prompt"]


def test_suggest_leaves_out_chapters_changed_during_the_call(client, project):
    """Deleted, written again or approved with a new text meanwhile: the answer read the old one."""
    slug = project["slug"]
    make_book(client, slug, [(t, f"Text {t}.") for t in ("Eins", "Zwei", "Drei", "Vier")])
    mara, jonas, tove = _people(client, slug)
    old = [_item(mara, tove, "rivalry", n) for n in (1, 2)]
    store.replace_proposals(slug, old)
    fresh = _item(mara, jonas, "family", 3)

    def meanwhile(call) -> dict:
        chapters.reopen(slug, 4)
        chapters.delete_chapter(slug, 4)
        chapters.reopen(slug, 3)
        # Its own approval has proposed something for the new text already
        chapters.add_version(slug, 3, "Ein neuer Text.", "edited")
        chapters.mark_approved(slug, 3, "Neu")
        store.replace_proposals(slug, [fresh], chapter=3)
        # Reopened only: the text is the one Claude read
        chapters.unlock_for_fix(slug, 2)
        pair = {"a": "Jonas", "b": "Tove", "label": ""}
        return {"relations": [{**pair, "kind": k, "chapter": n} for n, k in enumerate(KINDS, 1)]}

    FakeLLM({BookRelations: meanwhile}, strict=True).install()
    data = client.post(f"/api/projects/{slug}/relations/suggest").json()
    assert [(r["chapter"], r["kind"]) for r in data["relations"]] == [
        (1, "love"),
        (2, "enmity"),
        (3, "family"),
    ]


def test_approval_proposes_relations_without_a_call_of_its_own(client, project, claude):
    slug = project["slug"]
    _people(client, slug)
    client.post(f"/api/projects/{slug}/chapters", json={"title": "Das Licht"})
    draft(client, slug, 1)
    relation = {"a": "Mara", "b": "Jonas", "kind": "alliance", "label": "helfen sich"}

    class Shared(FakeLLM):
        splits_approval = True

    answer = {
        "summary": "Mara und Jonas helfen sich.",
        "timeline": {"time_anchor": "", "duration": "", "events": [], "states": []},
        "tracking": {"thread_events": [], "new_threads": [], "new_setups": [], "payoffs": []},
        "relations": {"relations": [relation]},
    }
    fake = Shared({"summary": answer})
    fake.install()
    assert accept(client, slug, 1).status_code == 200
    [shared] = fake.calls_for("summary")
    assert "relations" in shared["schema"]["properties"]
    assert not fake.calls_for(ProposedRelations)
    [stored] = store.list_relations(slug)
    assert (stored.kind, stored.chapter, stored.proposed) == ("alliance", 1, True)


def test_no_share_of_the_approval_call_without_two_characters(client, slug):
    _entity(client, slug, "Mara")
    assert service._chapter_prompt(slug, 1) is None
    fake = FakeLLM(strict=True)
    fake.install()
    service.propose(slug, 1)
    assert fake.calls == []


def test_relations_follow_a_character_into_the_series_and_a_rename(client, slug):
    mara, jonas, _tove = _people(client, slug)
    _add(client, slug, mara, jonas, label="vertraut Jonas")
    client.post(f"/api/projects/{slug}/bible/{jonas}/rename", json={"new_name": "Ole"})
    assert store.list_relations(slug)[0].label == "vertraut Ole"
    series = client.post("/api/series", json={"title": "Saga", "from_project": slug}).json()
    client.post(f"/api/series/{series['slug']}/volumes/{slug}/promote")
    data = _overview(client, slug)
    names = {c["id"]: c["name"] for c in data["characters"]}
    [relation] = data["relations"]
    assert (names[relation["a_id"]], names[relation["b_id"]]) == ("Mara", "Ole")
    assert relation["a_id"] < 0
    client.delete(f"/api/series/{series['slug']}/volumes/{slug}")
    [back] = store.list_relations(slug)
    assert back.a_id > 0 and back.label == "vertraut Ole"


def test_leftovers_of_a_former_series_do_not_reach_a_new_one(client, slug):
    mara, jonas, _tove = _people(client, slug)
    _add(client, slug, mara, jonas)
    series = client.post("/api/series", json={"title": "Saga", "from_project": slug}).json()
    client.post(f"/api/series/{series['slug']}/volumes/{slug}/promote")
    # An own entry of the same name: the series entry cannot be copied back
    with connect(slug) as conn:
        conn.execute(
            "INSERT INTO entities (type, name, created_at, updated_at)"
            " VALUES ('character', 'Mara', '2026-01-01', '2026-01-01')"
        )
    client.delete(f"/api/series/{series['slug']}/volumes/{slug}")
    assert store.list_relations(slug) == []
    response = client.post("/api/series", json={"title": "Neu", "from_project": slug})
    assert response.status_code == 201, response.text
    with connect(slug) as conn:
        assert conn.execute("SELECT COUNT(*) FROM relations").fetchone()[0] == 0


def test_deleting_a_chapter_drops_its_proposals(client, slug):
    mara, jonas, tove = _people(client, slug)
    store.replace_proposals(slug, [_item(mara, jonas, "love", 1), _item(mara, tove, "love", 2)])
    chapters.unlock_for_fix(slug, 2)
    chapters.delete_chapter(slug, 2)
    assert [r.chapter for r in store.list_relations(slug)] == [1]
