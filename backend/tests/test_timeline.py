import json

import pytest

from app.llm import client as llm
from tests.test_chapters import CHAPTER_ONE, draft, sse  # noqa: F401
from tests.workflow import accept


class TimelineClaude:
    """Fake Claude for the timeline: answers by schema and records all calls."""

    def __init__(self):
        self.calls = []
        self.stream_calls = []
        self.conflicts = []

    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        schema = kwargs.get("schema")
        prompt = kwargs["prompt"]
        if schema and "time_anchor" in schema["properties"]:
            return json.dumps(
                {
                    "time_anchor": "Tag 1, Abend",
                    "duration": "zwei Stunden",
                    "events": ["Mara entzündet das Licht", "Jonas ruft vom Hafen"],
                    "states": [
                        {
                            "name": "mara",  # case-insensitive match
                            "location": "Leuchtturm von Skarvik",
                            "condition": "Schnittwunde an der linken Hand",
                            "knowledge": "",
                            "possessions": "Schlüssel zur Lampe",
                            "relationships": "",
                            "special": "",
                        },
                        {
                            "name": "Unbekannte Person",  # not in the Bible: skipped
                            "location": "Hafen",
                            "condition": "",
                            "knowledge": "",
                            "possessions": "",
                            "relationships": "",
                            "special": "",
                        },
                    ],
                }
            )
        if schema and "conflicts" in schema["properties"]:
            return json.dumps({"conflicts": self.conflicts})
        if schema:
            return json.dumps({"entities": []})
        if "Fasse Kapitel" in prompt:
            return "Mara entzündet das Licht."
        raise AssertionError(f"Unexpected prompt: {prompt[-200:]}")

    def stream(self, **kwargs):
        self.stream_calls.append(kwargs)
        yield CHAPTER_ONE


@pytest.fixture
def claude():
    fake = TimelineClaude()
    llm.set_llm(fake)
    llm.set_stream_llm(fake.stream)
    return fake


@pytest.fixture
def book(client, project):
    slug = project["slug"]
    mara = client.post(
        f"/api/projects/{slug}/bible",
        json={"type": "character", "name": "Mara Lindqvist", "aliases": ["Mara"]},
    ).json()
    return slug, mara["id"]


def approve_chapter(client, slug, number):
    if number > 1 or not client.get(f"/api/projects/{slug}/chapters").json():
        client.post(f"/api/projects/{slug}/chapters", json={"title": f"K{number}"})
    draft(client, slug, number)
    response = accept(client, slug, number)
    assert response.status_code == 200


def test_approval_proposes_timeline_and_state(client, book, claude):
    slug, mara = book
    approve_chapter(client, slug, 1)

    overview = client.get(f"/api/projects/{slug}/timeline").json()
    chapter = overview["chapters"][0]
    assert chapter["timeline"]["time_anchor"] == "Tag 1, Abend"
    assert chapter["timeline"]["status"] == "proposed"
    assert chapter["timeline"]["events"] == ["Mara entzündet das Licht", "Jonas ruft vom Hafen"]
    assert len(chapter["states"]) == 1
    state = chapter["states"][0]
    assert state["entity_id"] == mara
    assert state["status"] == "proposed"
    assert state["condition"] == "Schnittwunde an der linken Hand"
    assert {e["name"] for e in overview["entities"]} == {"Mara Lindqvist"}

    confirmed = client.post(f"/api/projects/{slug}/timeline/1/confirm").json()
    assert confirmed["timeline"]["status"] == "confirmed"
    assert confirmed["states"][0]["status"] == "confirmed"


def test_repropose_keeps_confirmed_entries(client, book, claude):
    slug, mara = book
    approve_chapter(client, slug, 1)
    state_id = client.get(f"/api/projects/{slug}/timeline/1").json()["states"][0]["id"]
    client.patch(
        f"/api/projects/{slug}/timeline/states/{state_id}",
        json={"condition": "unverletzt", "status": "confirmed"},
    )
    client.put(f"/api/projects/{slug}/timeline/1", json={"time_anchor": "Mittsommer, Tag 1"})

    again = client.post(f"/api/projects/{slug}/timeline/1/propose").json()
    assert again["timeline"]["time_anchor"] == "Mittsommer, Tag 1"
    assert again["timeline"]["status"] == "confirmed"
    assert [s["condition"] for s in again["states"]] == ["unverletzt"]


def test_state_as_of_merges_changes(client, book, claude):
    slug, mara = book
    approve_chapter(client, slug, 1)
    approve_chapter(client, slug, 2)
    # Chapter 2: only the location changes, the injury stays
    state2 = client.get(f"/api/projects/{slug}/timeline/2").json()["states"][0]
    client.patch(
        f"/api/projects/{slug}/timeline/states/{state2['id']}",
        json={"location": "Hafen von Skarvik", "condition": "", "possessions": ""},
    )

    as_of_1 = client.get(f"/api/projects/{slug}/timeline/state?chapter=1").json()
    assert as_of_1["states"][0]["location"] == "Leuchtturm von Skarvik"
    as_of_2 = client.get(f"/api/projects/{slug}/timeline/state?chapter=2").json()
    merged = as_of_2["states"][0]
    assert merged["location"] == "Hafen von Skarvik"
    assert merged["condition"] == "Schnittwunde an der linken Hand"
    assert merged["since"] == {"location": 2, "condition": 1, "possessions": 1}
    assert as_of_2["time_anchor"] == "Tag 1, Abend"
    start = client.get(f"/api/projects/{slug}/timeline/state?chapter=0").json()
    assert start["states"] == []


def test_state_is_fed_into_next_chapter_context(client, book, claude):
    slug, _ = book
    approve_chapter(client, slug, 1)
    client.post(f"/api/projects/{slug}/chapters", json={"title": "K2"})
    client.put(f"/api/projects/{slug}/timeline/2", json={"time_anchor": "Tag 3, Morgen"})
    draft(client, slug, 2)

    prompt = claude.stream_calls[-1]["prompt"]
    assert "Zustand der Figuren am Ende von Kapitel 1" in prompt
    assert "Zustand (seit Kap. 1): Schnittwunde an der linken Hand" in prompt
    assert "Kapitel 1: Tag 1, Abend" in prompt
    assert "Zeitpunkt dieses Kapitels laut Autor: Tag 3, Morgen" in prompt
    # The first chapter had no state yet
    assert "Zustand der Figuren" not in claude.stream_calls[0]["prompt"]


def test_check_reports_conflicts(client, book, claude):
    slug, _ = book
    approve_chapter(client, slug, 1)
    client.post(f"/api/projects/{slug}/chapters", json={"title": "K2"})
    draft(client, slug, 2)
    claude.conflicts = [
        {
            "category": "injury",
            "severity": "high",
            "entity": "Mara Lindqvist",
            "quote": "Sie zündete die Lampe an.",
            "explanation": "Die Schnittwunde ist verschwunden.",
            "suggestion": "Verband erwähnen.",
        }
    ]
    report = client.post(f"/api/projects/{slug}/timeline/2/check").json()
    assert report["as_of"] == 1
    assert report["conflicts"][0]["category"] == "injury"
    check_prompt = claude.calls[-1]["prompt"]
    assert "Schnittwunde an der linken Hand" in check_prompt
    assert "Prüfe Kapitel 2" in check_prompt


def test_check_without_state_is_rejected(client, book, claude):
    slug, _ = book
    client.post(f"/api/projects/{slug}/chapters", json={"title": "K1"})
    draft(client, slug, 1)
    response = client.post(f"/api/projects/{slug}/timeline/1/check")
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "timeline.no_state"


def test_manual_states_and_errors(client, book, claude):
    slug, mara = book
    client.post(f"/api/projects/{slug}/chapters", json={"title": "K1"})
    created = client.post(
        f"/api/projects/{slug}/timeline/1/states",
        json={"entity_id": mara, "knowledge": "Kennt das Geheimnis des Leuchtturms"},
    )
    assert created.status_code == 201
    assert created.json()["status"] == "confirmed"

    duplicate = client.post(
        f"/api/projects/{slug}/timeline/1/states", json={"entity_id": mara, "location": "x"}
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "timeline.state_exists"

    unknown_chapter = client.put(f"/api/projects/{slug}/timeline/9", json={"time_anchor": "x"})
    assert unknown_chapter.status_code == 404

    state_id = created.json()["id"]
    assert client.delete(f"/api/projects/{slug}/timeline/states/{state_id}").status_code == 204
    missing = client.patch(f"/api/projects/{slug}/timeline/states/{state_id}", json={})
    assert missing.json()["detail"]["code"] == "timeline.state_not_found"


def test_deleted_entity_states_are_ignored(client, book, claude):
    slug, mara = book
    client.post(f"/api/projects/{slug}/chapters", json={"title": "K1"})
    client.post(
        f"/api/projects/{slug}/timeline/1/states", json={"entity_id": mara, "location": "Hafen"}
    )
    client.delete(f"/api/projects/{slug}/bible/{mara}")
    assert client.get(f"/api/projects/{slug}/timeline/1").json()["states"] == []
    assert client.get(f"/api/projects/{slug}/timeline/state?chapter=1").json()["states"] == []
